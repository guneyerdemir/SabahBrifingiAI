"""
SabahBrifingiAI Retail Edition — Merkezi FastAPI Uç Noktaları (Salt Okunur Karar Destek Mimarisi)
- Sabah brifingi derleme ve A4 PDF çıktısı
- Salt okunur ERP analiz veri aktarımı (`/api/retail/sync/events` — yalnızca ERP_SALES_IMPORT / ERP_SPOILAGE_IMPORT)
- Excel/CSV satış verisi önizleme ve analiz veritabanına içe aktarma (`/api/retail/upload/sales/*`)
- POS, manuel satış, kasa mutabakatı (/reconcile), manuel fire (/spoilage) ve manuel kesim (/prep)
  akışları ürün kapsamı dışında bırakılmıştır (403 Forbidden).
"""

import shutil
import tempfile
from pathlib import Path
from decimal import Decimal
from datetime import date, datetime
from typing import Dict, List, Any, Optional
from pydantic import BaseModel

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.app.models.base import get_db
from backend.app.models.retail import (
    RetailTenant, Branch, Product, SalesTransaction, SalesItem,
    SpoilageRecord, ProcessedEvent
)
from backend.app.reporting.retail_briefing_generator import generate_retail_morning_briefing
from backend.app.reporting.retail_ai_narrative import generate_retail_ai_narrative
from backend.app.reporting.retail_pdf_exporter import export_retail_briefing_to_pdf
from backend.app.adapters.retail_excel_adapter import RetailExcelAdapter
from backend.app.analytics.retail_kpi_engine import allocate_sales_item_fefo
from backend.app.core.config import settings
from backend.app.core.types import UnitConverter
from backend.app.core.auth import (
    get_current_user,
    get_current_tenant_id,
    assert_branch_access,
    log_security_violation,
    require_roles,
    AuthenticatedUser
)

router = APIRouter(prefix="/retail", tags=["Retail Edition"])

# İzinli salt okunur ERP analiz olay tipleri (POS/operasyonel olaylar hariç)
ALLOWED_ERP_SYNC_EVENT_TYPES = {"ERP_SALES_IMPORT", "ERP_SPOILAGE_IMPORT"}
DISABLED_POS_SYNC_EVENT_TYPES = {"SALES_CREATED", "SPOILAGE_LOGGED", "MANUAL_SALE", "POS_RECEIPT"}


# --- Pydantic Şemaları ---
class SyncEventItem(BaseModel):
    event_uuid: str
    branch_id: str
    sequence_no: int
    event_type: str
    payload: Dict[str, Any]
    occurred_at: Optional[datetime] = None


class SyncBatchRequest(BaseModel):
    branch_id: str
    events: List[SyncEventItem]


class ManualSaleItemRequest(BaseModel):
    product_id: str
    quantity: Decimal
    unit: str = "KG"
    unit_price_inc_vat: Decimal
    discount_amount: Decimal = Decimal("0.00")


class ManualSaleTransactionRequest(BaseModel):
    tenant_id: str
    branch_id: str
    receipt_no: str
    transaction_uuid: str
    cashier_id: Optional[str] = "Kasiyer_1"
    payment_method: str = "CREDIT_CARD"
    items: List[ManualSaleItemRequest]


class SpoilageEntryRequest(BaseModel):
    tenant_id: str
    branch_id: str
    product_id: str
    batch_id: Optional[str] = None
    quantity: Decimal
    unit_cost: Decimal
    reason: str
    notes: Optional[str] = None
    recorded_by: Optional[str] = "Usta_1"


class CuttingPrepRequest(BaseModel):
    tenant_id: str
    branch_id: str
    parent_batch_id: str
    child_product_id: str
    child_batch_code: str
    parent_consumed_qty: Decimal
    net_produced_qty: Decimal
    expiration_date: date
    operator_user_id: Optional[str] = "Usta_1"


# --- Uç Noktalar ---

def _resolve_briefing_branch_scope(
    db: Session,
    tenant_id: str,
    current_user: AuthenticatedUser,
    requested_branch_id: Optional[str]
) -> Optional[List[str]]:
    """
    Brifing ve PDF uç noktaları için kullanıcının yetkili şube kapsamını çözer.
    - Şube kısıtlı kullanıcı (tek veya çoklu şube) yalnızca kendi yetkili şubelerini görebilir.
    - İstemci farklı bir şube isterse 403 Forbidden + güvenlik denetim logu üretir.
    """
    allowed = current_user.get_authorized_branch_ids()
    if requested_branch_id is not None:
        cleaned = assert_branch_access(
            current_user,
            requested_branch_id,
            action="retail_briefing_read",
            require_branch_id=True
        )
        branch = db.query(Branch).filter(
            Branch.id == cleaned,
            Branch.tenant_id == tenant_id,
            Branch.is_active == True
        ).first()
        if not branch:
            log_security_violation(
                "RETAIL_BRIEFING_CROSS_TENANT_OR_UNKNOWN_BRANCH",
                user=current_user,
                details={"requested_branch_id": cleaned, "tenant_id": tenant_id}
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Güvenlik İhlali: Belirtilen şube ({cleaned}) bu işletmeye ait değil veya erişim yetkiniz yok."
            )
        return [branch.id]
    return allowed


@router.get("/briefing/latest")
def get_latest_briefing(
    target_date: Optional[date] = None,
    branch_id: Optional[str] = Query(None),
    tenant_id: str = Depends(get_current_tenant_id),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Güncel Sabah Yönetici Brifingini ve AI anlatımını döner (tenant ve şube izolasyonlu)."""
    tenant = db.query(RetailTenant).filter(RetailTenant.id == tenant_id, RetailTenant.is_active == True).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Sistemde aktif işletme (tenant) bulunamadı.")

    allowed_branches = _resolve_briefing_branch_scope(db, tenant.id, current_user, branch_id)
    briefing = generate_retail_morning_briefing(
        db,
        tenant_id=tenant.id,
        target_date=target_date,
        allowed_branch_ids=allowed_branches
    )
    narrative = generate_retail_ai_narrative(briefing)
    briefing["ai_narrative"] = narrative
    briefing["tenant_name"] = tenant.name
    return briefing


@router.get("/briefing/pdf")
def download_briefing_pdf(
    target_date: Optional[date] = None,
    branch_id: Optional[str] = Query(None),
    tenant_id: str = Depends(get_current_tenant_id),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Sabah Brifingi A4 PDF dokümanını oluşturur ve indirir (tenant ve şube izolasyonlu)."""
    tenant = db.query(RetailTenant).filter(RetailTenant.id == tenant_id, RetailTenant.is_active == True).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Sistemde aktif işletme bulunamadı.")

    allowed_branches = _resolve_briefing_branch_scope(db, tenant.id, current_user, branch_id)
    briefing = generate_retail_morning_briefing(
        db,
        tenant_id=tenant.id,
        target_date=target_date,
        allowed_branch_ids=allowed_branches
    )
    narrative = generate_retail_ai_narrative(briefing)
    pdf_path = export_retail_briefing_to_pdf(briefing, narrative, tenant_name=tenant.name)

    return FileResponse(
        str(pdf_path),
        media_type="application/pdf",
        filename=pdf_path.name
    )


@router.post("/sync/events")
def sync_branch_events(
    request: SyncBatchRequest,
    tenant_id: str = Depends(get_current_tenant_id),
    current_user: AuthenticatedUser = Depends(require_roles(["ADMIN", "MANAGER", "BRANCH_OPERATOR", "OPERATOR"])),
    db: Session = Depends(get_db)
):
    """
    ERP sisteminden alınan satış ve fire verilerini analiz veritabanına aktaran idempotent uç nokta.
    - `SALES_CREATED` ve benzeri POS/operasyonel satış oluşturma olayları kesin olarak engellenir.
    - Yalnızca `ERP_SALES_IMPORT` ve `ERP_SPOILAGE_IMPORT` salt okunur analiz aktarım olayları kabul edilir.
    - Tüm kayıtlar oturumdaki doğrulanmış `tenant_id` ve `request.branch_id` ile sınırlandırılır.
    """
    target_branch_id = assert_branch_access(
        current_user,
        request.branch_id,
        action="erp_sync_events",
        require_branch_id=True
    )

    branch = db.query(Branch).filter(Branch.id == target_branch_id, Branch.tenant_id == tenant_id).first()
    if not branch:
        log_security_violation(
            "ERP_SYNC_CROSS_TENANT_BRANCH",
            user=current_user,
            details={"requested_branch_id": target_branch_id, "tenant_id": tenant_id}
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Belirtilen şube ({request.branch_id}) bu işletmeye (tenant) ait değil veya bulunamadı."
        )

    processed_count = 0
    already_processed_count = 0
    quarantined_count = 0
    rejected_pos_count = 0
    results = []

    for ev in request.events:
        # 1. POS / Manuel Satış Oluşturma Olaylarını Kesin Olarak Reddet
        ev_type_upper = (ev.event_type or "").strip().upper()
        if ev_type_upper in DISABLED_POS_SYNC_EVENT_TYPES:
            rejected_pos_count += 1
            quarantined_count += 1
            results.append({
                "event_uuid": ev.event_uuid,
                "status": "REJECTED_POS_FLOW",
                "error": (
                    f"SabahBrifingiAI bir POS / satış yazılımı değildir. "
                    f"'{ev.event_type}' olayı ile operasyonel kayıt oluşturma devre dışı bırakılmıştır. "
                    f"Analiz amaçlı ERP veri aktarımı için 'ERP_SALES_IMPORT' veya 'ERP_SPOILAGE_IMPORT' kullanınız."
                )
            })
            continue

        if ev_type_upper not in ALLOWED_ERP_SYNC_EVENT_TYPES:
            quarantined_count += 1
            results.append({
                "event_uuid": ev.event_uuid,
                "status": "QUARANTINED",
                "error": f"Desteklenmeyen olay tipi: '{ev.event_type}'. İzin verilenler: {sorted(ALLOWED_ERP_SYNC_EVENT_TYPES)}"
            })
            continue

        # 2. Idempotency Kontrolü
        exists = db.query(ProcessedEvent).filter(ProcessedEvent.event_uuid == ev.event_uuid).first()
        if exists:
            already_processed_count += 1
            results.append({"event_uuid": ev.event_uuid, "status": "ALREADY_PROCESSED"})
            continue

        try:
            p = ev.payload or {}

            # Payload tenant/branch manipülasyonuna karşı çapraz doğrulama
            if p.get("tenant_id") and p.get("tenant_id") != tenant_id:
                log_security_violation(
                    "ERP_SYNC_PAYLOAD_TENANT_SPOOF",
                    user=current_user,
                    details={"event_uuid": ev.event_uuid, "payload_tenant_id": p.get("tenant_id")}
                )
                raise ValueError("Payload tenant_id, oturum kiracısı ile uyuşmuyor.")
            if p.get("branch_id") and p.get("branch_id") != request.branch_id:
                log_security_violation(
                    "ERP_SYNC_PAYLOAD_BRANCH_SPOOF",
                    user=current_user,
                    details={"event_uuid": ev.event_uuid, "payload_branch_id": p.get("branch_id")}
                )
                raise ValueError("Payload branch_id, hedef şube ile uyuşmuyor.")
            if ev.branch_id != request.branch_id:
                log_security_violation(
                    "ERP_SYNC_EVENT_BRANCH_MISMATCH",
                    user=current_user,
                    details={"event_uuid": ev.event_uuid, "event_branch_id": ev.branch_id}
                )
                raise ValueError("Olay branch_id, istek şubesi ile uyuşmuyor.")

            tx_result_status = "SYNCED"
            tx_unallocated_qty = Decimal("0.000")

            if ev_type_upper == "ERP_SALES_IMPORT":
                # Salt okunur ERP satış verisinin analiz veritabanına aktarımı
                tx = SalesTransaction(
                    tenant_id=tenant_id,
                    branch_id=request.branch_id,
                    receipt_no=str(p["receipt_no"]),
                    transaction_uuid=ev.event_uuid,
                    cashier_id=p.get("cashier_id"),
                    transaction_time=datetime.fromisoformat(p["transaction_time"]) if "transaction_time" in p else datetime.utcnow(),
                    payment_method=p.get("payment_method", "ERP_SUMMARY"),
                    gross_amount=Decimal(str(p["gross_amount"])),
                    discount_amount=Decimal(str(p.get("discount_amount", 0.0))),
                    net_amount_ex_vat=Decimal(str(p["net_amount_ex_vat"])),
                    vat_amount=Decimal(str(p["vat_amount"])),
                    total_cost_amount=Decimal("0.00"),
                    status="COMPLETED",
                    data_source="ERP_IMPORT",
                    notes=p.get("notes") or "ERP salt okunur analiz aktarımı"
                )
                db.add(tx)
                db.flush()

                tx_cogs = Decimal("0.00")
                unallocated_details = []
                for it in p.get("items", []):
                    prod = db.query(Product).filter(
                        Product.id == it["product_id"],
                        Product.tenant_id == tenant_id
                    ).first()
                    if not prod:
                        raise ValueError(f"Ürün ({it['product_id']}) bu işletmeye ait değil veya bulunamadı.")

                    item_unit = it.get("unit", prod.unit or "KG")
                    item = SalesItem(
                        transaction_id=tx.id,
                        product_id=prod.id,
                        quantity=Decimal(str(it["quantity"])),
                        unit=item_unit,
                        unit_price_inc_vat=Decimal(str(it["unit_price_inc_vat"])),
                        discount_amount=Decimal(str(it.get("discount_amount", 0.0))),
                        net_amount_ex_vat=Decimal(str(it["net_amount_ex_vat"])),
                        vat_rate=Decimal(str(it.get("vat_rate", "0.0100"))),
                        total_cost_amount=Decimal("0.00")
                    )
                    db.add(item)
                    db.flush()

                    # Analitik maliyet (COGS/FEFO) hesaplaması (tenant + birim kontrollü)
                    allocs, item_cost, unalloc = allocate_sales_item_fefo(
                        db=db,
                        branch_id=request.branch_id,
                        product_id=prod.id,
                        required_qty=Decimal(str(it["quantity"])),
                        sales_item_id=item.id,
                        event_uuid=ev.event_uuid,
                        sales_date=tx.transaction_time.date() if tx.transaction_time else None,
                        tenant_id=tenant_id,
                        unit=item_unit
                    )
                    item.total_cost_amount = item_cost
                    tx_cogs += item_cost
                    if unalloc > Decimal("0.000"):
                        tx_unallocated_qty += unalloc
                        unallocated_details.append(f"{prod.sku_code}:{unalloc}")

                tx.total_cost_amount = tx_cogs
                if tx_unallocated_qty > Decimal("0.000"):
                    # Eksik stok tahsisinde işlem otomatik COMPLETED yapılmaz; mutabakata alınır
                    tx.status = "RECONCILIATION_REQ"
                    tx.notes = (
                        f"{tx.notes or ''} | EKSIK_FEFO_TAHSIS: {', '.join(unallocated_details)} "
                        f"(Maliyet eksik; stok mutabakatı gerekli)"
                    ).strip(" |")
                    tx_result_status = "RECONCILIATION_REQ"

            elif ev_type_upper == "ERP_SPOILAGE_IMPORT":
                # ERP kaynaklı fire verisinin analiz veritabanına salt okunur aktarımı
                prod = db.query(Product).filter(
                    Product.id == p["product_id"],
                    Product.tenant_id == tenant_id
                ).first()
                if not prod:
                    raise ValueError(f"Ürün ({p['product_id']}) bu işletmeye ait değil veya bulunamadı.")

                loss = UnitConverter.round_currency(Decimal(str(p["quantity"])) * Decimal(str(p["unit_cost"])))
                sp = SpoilageRecord(
                    tenant_id=tenant_id,
                    branch_id=request.branch_id,
                    product_id=prod.id,
                    batch_id=p.get("batch_id"),
                    quantity=Decimal(str(p["quantity"])),
                    unit_cost=Decimal(str(p["unit_cost"])),
                    total_loss_amount=loss,
                    reason=p.get("reason", "ERP_SPOILAGE"),
                    is_prep_loss=bool(p.get("is_prep_loss", False)),
                    notes=p.get("notes") or "ERP fire verisi analiz aktarımı"
                )
                db.add(sp)

            # İşlendi olarak kaydet
            proc = ProcessedEvent(
                event_uuid=ev.event_uuid,
                branch_id=request.branch_id,
                sequence_no=ev.sequence_no,
                event_type=ev_type_upper
            )
            db.add(proc)

            # Şube son senkronizasyon zamanını güncelle
            branch.last_sync_at = datetime.utcnow()
            branch.sync_status = "HEALTHY"

            db.commit()
            processed_count += 1
            res_entry = {"event_uuid": ev.event_uuid, "status": tx_result_status}
            if tx_unallocated_qty > Decimal("0.000"):
                res_entry["unallocated_qty"] = str(tx_unallocated_qty)
                res_entry["cost_complete"] = False
            results.append(res_entry)

        except Exception as e:
            db.rollback()
            quarantined_count += 1
            results.append({
                "event_uuid": ev.event_uuid,
                "status": "QUARANTINED",
                "error": str(e)
            })

    return {
        "branch_id": request.branch_id,
        "processed_count": processed_count,
        "already_processed_count": already_processed_count,
        "quarantined_count": quarantined_count,
        "rejected_pos_count": rejected_pos_count,
        "results": results
    }


@router.post("/transactions/{transaction_uuid}/reconcile", deprecated=True)
def reconcile_sales_transaction(
    transaction_uuid: str,
    tenant_id: str = Depends(get_current_tenant_id),
    current_user: AuthenticatedUser = Depends(require_roles(["ADMIN"])),
    db: Session = Depends(get_db)
):
    """
    ÜRÜN KAPSAMINDAN ÇIKARILDI:
    SabahBrifingiAI bir POS veya kasa mutabakat yazılımı değildir.
    Satış işlemlerini kesinleştiren mutabakat (/reconcile) akışı devre dışı bırakılmıştır.
    """
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=(
            "SabahBrifingiAI bir POS / kasa mutabakat yazılımı değildir. "
            "Satış işlemini kesinleştirme (/reconcile) akışı ürün kapsamından çıkarılmıştır."
        )
    )


def _save_temp_upload_with_limit(file: UploadFile, suffix: str) -> Path:
    """Yüklenen dosyayı MAX_UPLOAD_SIZE_MB sınırını denetleyerek geçici dosyaya yazar."""
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    total_bytes = 0
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    tmp_path = Path(tmp.name)
    try:
        with tmp:
            while chunk := file.file.read(1024 * 1024):
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Dosya boyutu {settings.MAX_UPLOAD_SIZE_MB} MB sınırını aşıyor."
                    )
                tmp.write(chunk)
        return tmp_path
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


@router.post("/upload/sales/preview")
def upload_sales_preview(
    file: UploadFile = File(...),
    current_user: AuthenticatedUser = Depends(require_roles(["ADMIN", "MANAGER", "OPERATOR"]))
):
    """Excel veya CSV satış dosyasını okur, sütunları eşler ve salt okunur analiz önizlemesi sunar."""
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in [".xlsx", ".xls", ".csv"]:
        raise HTTPException(status_code=400, detail="Yalnızca .xlsx, .xls ve .csv dosyaları kabul edilir.")

    tmp_path = _save_temp_upload_with_limit(file, suffix)

    try:
        preview = RetailExcelAdapter.parse_and_validate(tmp_path)
        return preview
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


@router.post("/upload/sales/confirm")
def confirm_sales_upload(
    file: UploadFile = File(...),
    branch_id: str = Query(...),
    tenant_id: str = Depends(get_current_tenant_id),
    current_user: AuthenticatedUser = Depends(require_roles(["ADMIN", "MANAGER", "OPERATOR"])),
    db: Session = Depends(get_db)
):
    """
    Önizlemesi onaylanan Excel/CSV satış verisini YALNIZCA yerel analiz veritabanına aktarır.
    Kaynak ERP'ye yazmaz; satış fişi, kasa hareketi, fatura veya tahsilat oluşturmaz.
    """
    branch_id = assert_branch_access(
        current_user,
        branch_id,
        action="upload_sales_confirm",
        require_branch_id=True
    )

    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in [".xlsx", ".xls", ".csv"]:
        raise HTTPException(status_code=400, detail="Yalnızca .xlsx, .xls ve .csv dosyaları kabul edilir.")

    branch = db.query(Branch).filter(Branch.id == branch_id, Branch.tenant_id == tenant_id).first()
    if not branch:
        raise HTTPException(status_code=404, detail="Belirtilen şube bulunamadı veya işletmenize ait değil.")

    tmp_path = _save_temp_upload_with_limit(file, suffix)

    try:
        parsed = RetailExcelAdapter.parse_and_validate(tmp_path)
        commit_res = RetailExcelAdapter.commit_to_database(
            db=db,
            parsed_preview=parsed,
            tenant_id=tenant_id,
            branch_id=branch_id,
            imported_by=current_user.id
        )
        return {
            **commit_res,
            "import_mode": "ANALYTICS_READ_ONLY_IMPORT",
            "erp_write_performed": False
        }
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


@router.post("/sales/manual", deprecated=True)
def create_manual_sale(
    req: ManualSaleTransactionRequest,
    tenant_id: str = Depends(get_current_tenant_id),
    current_user: AuthenticatedUser = Depends(require_roles(["ADMIN", "MANAGER"])),
    db: Session = Depends(get_db)
):
    """
    ÜRÜN KAPSAMINDAN ÇIKARILDI:
    SabahBrifingiAI bir POS veya satış kayıt programı DEĞİLDİR.
    Manuel satış işlemi oluşturma kesin olarak devre dışı bırakılmıştır.
    """
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=(
            "SabahBrifingiAI bir POS / satış yazılımı değildir. "
            "Satış işlemleri yalnızca mevcut ERP sisteminden veya Excel/CSV aktarımından "
            "salt okunur analiz amacıyla alınabilir. Manuel operasyonel satış oluşturma işlemi devre dışı bırakılmıştır."
        )
    )


@router.post("/spoilage", deprecated=True)
def create_spoilage_record(
    req: SpoilageEntryRequest,
    tenant_id: str = Depends(get_current_tenant_id),
    current_user: AuthenticatedUser = Depends(require_roles(["ADMIN", "MANAGER"])),
    db: Session = Depends(get_db)
):
    """
    VARSAYILAN ÜRÜN KAPSAMINDA DEVRE DIŞI:
    SabahBrifingiAI salt okunur bir karar destek sistemidir; manuel stok/fire hareketi oluşturmaz.
    Fire ve zayiat verileri mevcut ERP sisteminden analiz amacıyla salt okunur olarak alınır.
    Mevcut stok defteri ve geçmiş fire kayıtları analiz için korunmaktadır.
    """
    if req.tenant_id != tenant_id:
        raise HTTPException(status_code=403, detail="Farklı bir işletme adına işlem yapılamaz.")
    if current_user.branch_id and current_user.branch_id != req.branch_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Yetkisiz şube: Yalnızca yetkili olduğunuz şube ({current_user.branch_id}) için işlem yapabilirsiniz."
        )

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=(
            "SabahBrifingiAI salt okunur bir karar destek sistemidir. "
            "Varsayılan ürün kapsamında manuel fire / operasyonel stok hareketi oluşturma devre dışı bırakılmıştır. "
            "Fire verileri yalnızca ERP sisteminden salt okunur analiz amacıyla alınır."
        )
    )


@router.post("/prep", deprecated=True)
def create_cutting_prep(
    req: CuttingPrepRequest,
    tenant_id: str = Depends(get_current_tenant_id),
    current_user: AuthenticatedUser = Depends(require_roles(["ADMIN", "MANAGER"])),
    db: Session = Depends(get_db)
):
    """
    VARSAYILAN ÜRÜN KAPSAMINDA DEVRE DIŞI:
    SabahBrifingiAI salt okunur bir karar destek sistemidir; manuel kesim/hazırlık stok hareketi oluşturmaz.
    Hazırlık ve dönüşüm verileri mevcut ERP sisteminden analiz amacıyla salt okunur olarak alınır.
    """
    if req.tenant_id != tenant_id:
        raise HTTPException(status_code=403, detail="Farklı bir işletme adına işlem yapılamaz.")
    if current_user.branch_id and current_user.branch_id != req.branch_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Yetkisiz şube: Yalnızca yetkili olduğunuz şube ({current_user.branch_id}) için işlem yapabilirsiniz."
        )

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=(
            "SabahBrifingiAI salt okunur bir karar destek sistemidir. "
            "Varsayılan ürün kapsamında manuel kesim/hazırlık stok hareketi oluşturma devre dışı bırakılmıştır. "
            "Hazırlık verileri yalnızca ERP sisteminden salt okunur analiz amacıyla alınır."
        )
    )


@router.get("/branches")
def list_retail_branches(
    tenant_id: str = Depends(get_current_tenant_id),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Şubeleri ve senkronizasyon durumlarını listeler (şube kısıtlı kullanıcılar kendi şubesini görür)."""
    query = db.query(Branch).filter(
        Branch.tenant_id == tenant_id,
        Branch.is_active == True
    )
    allowed_branches = current_user.get_authorized_branch_ids()
    if allowed_branches is not None:
        query = query.filter(Branch.id.in_(allowed_branches))
    branches = query.order_by(Branch.code.asc()).all()
    return [
        {
            "id": b.id,
            "code": b.code,
            "name": b.name,
            "city": b.city,
            "target_daily_turnover": b.target_daily_turnover,
            "last_sync_at": b.last_sync_at.isoformat() if b.last_sync_at else None,
            "sync_status": b.sync_status
        }
        for b in branches
    ]
