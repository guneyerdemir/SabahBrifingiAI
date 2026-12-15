import os
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, UploadFile, File, Form, Query, HTTPException, Depends
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.core.security import sanitize_filename
from backend.app.core.auth import require_roles, log_security_violation, AuthenticatedUser
from backend.app.models.base import get_db
from backend.app.models.production import Tenant, UploadBatch, ProductionRecord, DowntimeRecord, OrderRecord
from backend.app.adapters.excel_adapter import ExcelAdapter
from backend.app.schemas.upload import FileInspectResponse, ColumnMappingRequest, ImportSummary

router = APIRouter(prefix="/upload", tags=["Upload"])

UPLOAD_TEMP_DIR = settings.STORAGE_DIR / "temp_uploads"
UPLOAD_TEMP_DIR.mkdir(parents=True, exist_ok=True)

@router.post("/inspect", response_model=FileInspectResponse)
async def inspect_uploaded_file(
    file: UploadFile = File(...),
    current_user: AuthenticatedUser = Depends(require_roles(["ADMIN", "MANAGER", "OPERATOR"]))
):
    """
    Excel veya CSV dosyasını sunucuya alır, biçimini inceler,
    sütunları ve otomatik eşleştirme önerilerini döner.
    """
    clean_name = sanitize_filename(file.filename or "upload.xlsx")
    suffix = Path(clean_name).suffix.lower()
    if suffix not in [".xlsx", ".xls", ".csv", ".txt"]:
        raise HTTPException(status_code=400, detail="Yalnızca .xlsx, .xls veya .csv dosyaları desteklenir.")
        
    temp_path = UPLOAD_TEMP_DIR / f"{uuid.uuid4().hex}_{clean_name}"
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    total_bytes = 0
    try:
        with open(temp_path, "wb") as buffer:
            while chunk := file.file.read(1024 * 1024):
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    raise HTTPException(status_code=413, detail=f"Dosya boyutu {settings.MAX_UPLOAD_SIZE_MB} MB sınırını aşıyor.")
                buffer.write(chunk)
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise
        
    try:
        adapter = ExcelAdapter(str(temp_path))
        inspect_res = adapter.inspect()
        inspect_res["file_name"] = temp_path.name # Geçici dosya adı saklama
        return inspect_res
    except Exception as e:
        if temp_path.exists():
            temp_path.unlink()
        raise HTTPException(status_code=422, detail=f"Dosya okuma hatası: {str(e)}")


@router.post("/confirm", response_model=ImportSummary)
async def confirm_and_import_data(
    temp_file_name: str = Form(...),
    dataset_type: str = Form("COMBINED"), # PRODUCTION, DOWNTIME, ORDER, COMBINED
    mappings_json: str = Form(...), # JSON string
    client_tenant_id: Optional[str] = Query(None),
    current_user: AuthenticatedUser = Depends(require_roles(["ADMIN", "MANAGER", "OPERATOR"])),
    db: Session = Depends(get_db)
):
    """
    Kullanıcının doğruladığı sütun eşleştirmeleriyle veriyi içe aktarır
    ve ilişkisel veritabanına kaydeder.
    """
    import json
    try:
        mappings = json.loads(mappings_json)
    except Exception:
        raise HTTPException(status_code=400, detail="Geçersiz mappings JSON formatı.")
        
    safe_name = sanitize_filename(temp_file_name)
    file_path = (UPLOAD_TEMP_DIR / safe_name).resolve()
    if not file_path.is_relative_to(UPLOAD_TEMP_DIR.resolve()):
        raise HTTPException(status_code=400, detail="Geçersiz dosya yolu.")
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Yüklenen geçici dosya bulunamadı veya süresi doldu.")
        
    adapter = ExcelAdapter(str(file_path))
    file_hash = adapter.file_hash
    
    # 1. Sunucu tarafında doğrulanmış Tenant izolasyonu
    if not current_user.tenant_id or not current_user.tenant_id.strip():
        log_security_violation("UPLOAD_MISSING_TENANT_ID", user=current_user)
        raise HTTPException(
            status_code=403,
            detail="Güvenlik İhlali: Eksik işletme (tenant) kimliği ile veri yüklenemez."
        )
    user_tid = current_user.tenant_id.strip()
    if client_tenant_id is not None and client_tenant_id.strip() != user_tid:
        log_security_violation(
            "UPLOAD_CROSS_TENANT_ATTEMPT",
            user=current_user,
            details={"requested_tenant_id": client_tenant_id}
        )
        raise HTTPException(
            status_code=403,
            detail=f"Güvenlik İhlali: Farklı bir işletme ({client_tenant_id}) adına veri yüklenemez."
        )

    tenant = db.query(Tenant).filter(Tenant.id == user_tid).first()
    if tenant is None:
        tenant = Tenant(id=user_tid, name=f"Fabrika ({user_tid})")
        db.add(tenant)
        db.commit()
        db.refresh(tenant)
        
    # 2. Mükerrer dosya kontrolü (kiracı kapsamlı)
    existing_batch = db.query(UploadBatch).filter(
        UploadBatch.tenant_id == tenant.id,
        UploadBatch.file_hash == file_hash
    ).first()
    if existing_batch:
        # İsteğe bağlı: Uyarı verebilir veya yeniden işleyebilir
        pass
        
    # 3. Veriyi dönüştür ve doğrula
    extracted = adapter.extract_and_normalize(mappings, dataset_type)
    
    # 4. UploadBatch oluştur
    batch = UploadBatch(
        tenant_id=tenant.id,
        file_name=safe_name,
        file_hash=file_hash,
        dataset_type=dataset_type,
        data_period_start=extracted["period_start"],
        data_period_end=extracted["period_end"],
        total_rows=extracted["total_rows"],
        valid_rows=extracted["valid_rows"],
        error_rows=extracted["error_rows"],
        error_details=extracted["errors"],
        status="PROCESSED" if extracted["error_rows"] == 0 else "PARTIAL"
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)
    
    # 5. Kayıtları ilgili tablolara ekle
    records = extracted["records"]
    for r in records:
        r_date = r.get("record_date") or extracted["period_start"] or datetime.utcnow().date()
        
        # Üretim Kaydı
        if r.get("planned_qty") is not None or r.get("actual_qty") is not None or dataset_type in ["PRODUCTION", "COMBINED"]:
            prod_rec = ProductionRecord(
                batch_id=batch.id,
                tenant_id=tenant.id,
                record_date=r_date,
                shift=r.get("shift"),
                work_center=r.get("work_center"),
                machine_code=r.get("machine_code", "GENEL"),
                product_code=r.get("product_code"),
                product_name=r.get("product_name"),
                planned_qty=r.get("planned_qty"),
                actual_qty=r.get("actual_qty"),
                good_qty=r.get("good_qty"),
                scrap_qty=r.get("scrap_qty"),
                planned_runtime_min=r.get("planned_runtime_min"),
                actual_runtime_min=r.get("actual_runtime_min")
            )
            db.add(prod_rec)
            
        # Duruş Kaydı (Eğer duruş süresi varsa veya DOWNTIME dosyasıysa)
        if (r.get("duration_min") is not None and r.get("duration_min") > 0) or dataset_type == "DOWNTIME":
            if r.get("duration_min") is not None and r.get("duration_min") > 0:
                down_rec = DowntimeRecord(
                    batch_id=batch.id,
                    tenant_id=tenant.id,
                    record_date=r_date,
                    shift=r.get("shift"),
                    machine_code=r.get("machine_code", "GENEL"),
                    category=r.get("category", "UNPLANNED"),
                    reason=r.get("reason", "Belirtilmemiş Duruş"),
                    duration_min=r.get("duration_min", 0.0)
                )
                db.add(down_rec)
                
        # Sipariş Kaydı
        if r.get("order_no") is not None or dataset_type == "ORDER":
            if r.get("order_no") is not None:
                ord_rec = OrderRecord(
                    batch_id=batch.id,
                    tenant_id=tenant.id,
                    order_no=r.get("order_no"),
                    customer_name=r.get("customer_name"),
                    product_code=r.get("product_code") or "TANIMSIZ",
                    order_qty=r.get("order_qty") or 0.0,
                    delivered_qty=r.get("delivered_qty") or 0.0,
                    planned_delivery_date=r.get("planned_delivery_date") or r_date,
                    actual_delivery_date=r.get("actual_delivery_date"),
                    status="DELIVERED" if (r.get("delivered_qty") or 0) >= (r.get("order_qty") or 0) else "PENDING"
                )
                db.add(ord_rec)
                
    db.commit()
    
    file_path.unlink(missing_ok=True)
    return ImportSummary(
        batch_id=batch.id,
        file_name=safe_name,
        dataset_type=dataset_type,
        total_rows=extracted["total_rows"],
        valid_rows=extracted["valid_rows"],
        error_rows=extracted["error_rows"],
        errors_sample=extracted["errors"],
        period_start=extracted["period_start"],
        period_end=extracted["period_end"],
        status=batch.status,
        message=f"{extracted['valid_rows']} satır başarıyla içeri aktarıldı. {extracted['error_rows']} satırda hata tespit edildi."
    )
