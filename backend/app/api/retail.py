"""
SabahBrifingiAI Retail Edition — Merkezi FastAPI Uç Noktaları
- Sabah brifingi derleme ve A4 PDF çıktısı
- Idempotent şube olay senkronizasyonu (`/api/retail/sync/events`)
- Excel/CSV satış yükleme ve önizleme
- Hızlı manuel satış, fire ve kesim/hazırlık API'leri
"""

import shutil
import tempfile
from pathlib import Path
from decimal import Decimal
from datetime import date, datetime
from typing import Dict, List, Any, Optional
from pydantic import BaseModel, Field

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import func

from backend.app.models.base import get_db
from backend.app.models.retail import (
    RetailTenant, Branch, Product, ProductBatch, SalesTransaction, SalesItem,
    SpoilageRecord, ProcessedEvent, OutboxEvent, AuditLog
)
from backend.app.reporting.retail_briefing_generator import generate_retail_morning_briefing
from backend.app.reporting.retail_ai_narrative import generate_retail_ai_narrative
from backend.app.reporting.retail_pdf_exporter import export_retail_briefing_to_pdf
from backend.app.adapters.retail_excel_adapter import RetailExcelAdapter
from backend.app.analytics.retail_kpi_engine import allocate_sales_item_fefo
from backend.app.analytics.atomic_prep_service import execute_cutting_prep, CuttingPrepError
from backend.app.core.config import settings
from backend.app.core.types import UnitConverter
from backend.app.core.auth import (
    get_current_user,
    get_current_tenant_id,
    require_roles,
    AuthenticatedUser
)

router = APIRouter(prefix="/retail", tags=["Retail Edition"])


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

@router.get("/briefing/latest")
def get_latest_briefing(
    target_date: Optional[date] = None,
    tenant_id: str = Depends(get_current_tenant_id),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Güncel Sabah Yönetici Brifingini ve AI anlatımını döner."""
    tenant = db.query(RetailTenant).filter(RetailTenant.id == tenant_id, RetailTenant.is_active == True).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Sistemde aktif işletme (tenant) bulunamadı.")

    briefing = generate_retail_morning_briefing(db, tenant_id=tenant.id, target_date=target_date)
    narrative = generate_retail_ai_narrative(briefing)
    briefing["ai_narrative"] = narrative
    briefing["tenant_name"] = tenant.name
    return briefing


@router.get("/briefing/pdf")
def download_briefing_pdf(
    target_date: Optional[date] = None,
    tenant_id: str = Depends(get_current_tenant_id),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Sabah Brifingi A4 PDF dokümanını oluşturur ve indirir."""
    tenant = db.query(RetailTenant).filter(RetailTenant.id == tenant_id, RetailTenant.is_active == True).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Sistemde aktif işletme bulunamadı.")

    briefing = generate_retail_morning_briefing(db, tenant_id=tenant.id, target_date=target_date)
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
    db: Session = Depends(get_db)
):
    """
    Şube yerel SQLite outbox kuyruğundan gelen olayları işleyen idempotent uç nokta.
    Mükerrer gelen event_uuid'ler ikinci kez işletilmez.
    """
    branch = db.query(Branch).filter(Branch.id == request.branch_id, Branch.tenant_id == tenant_id).first()
    if not branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Belirtilen şube ({request.branch_id}) bu işletmeye (tenant) ait değil veya bulunamadı."
        )

    processed_count = 0
    already_processed_count = 0
    quarantined_count = 0
    results = []

    for ev in request.events:
        # 1. Idempotency Kontrolü
        exists = db.query(ProcessedEvent).filter(ProcessedEvent.event_uuid == ev.event_uuid).first()
        if exists:
            already_processed_count += 1
            results.append({"event_uuid": ev.event_uuid, "status": "ALREADY_PROCESSED"})
            continue

        try:
            # 2. Olay Tipine Göre İşle
            if ev.event_type == "SALES_CREATED":
                # Satış işlemi
                p = ev.payload
                is_offline = p.get("is_offline", False) or (p.get("status") == "PENDING")
                tx_status = "PENDING" if is_offline else p.get("status", "SETTLED")
                tx_notes = "Offline Kayıt - Merkeze Aktarıldı (Doğrulama Bekliyor)" if is_offline else p.get("notes")

                tx = SalesTransaction(
                    tenant_id=p["tenant_id"],
                    branch_id=p["branch_id"],
                    receipt_no=p["receipt_no"],
                    transaction_uuid=ev.event_uuid,
                    cashier_id=p.get("cashier_id"),
                    transaction_time=datetime.fromisoformat(p["transaction_time"]) if "transaction_time" in p else datetime.utcnow(),
                    payment_method=p.get("payment_method", "CREDIT_CARD"),
                    gross_amount=Decimal(str(p["gross_amount"])),
                    discount_amount=Decimal(str(p.get("discount_amount", 0.0))),
                    net_amount_ex_vat=Decimal(str(p["net_amount_ex_vat"])),
                    vat_amount=Decimal(str(p["vat_amount"])),
                    total_cost_amount=Decimal("0.00"),
                    status=tx_status,
                    data_source="OFFLINE_QUEUE" if is_offline else "MANUAL_ENTRY",
                    notes=tx_notes
                )
                db.add(tx)
                db.flush()

                tx_cogs = Decimal("0.00")
                for it in p.get("items", []):
                    item = SalesItem(
                        transaction_id=tx.id,
                        product_id=it["product_id"],
                        quantity=Decimal(str(it["quantity"])),
                        unit=it.get("unit", "KG"),
                        unit_price_inc_vat=Decimal(str(it["unit_price_inc_vat"])),
                        discount_amount=Decimal(str(it.get("discount_amount", 0.0))),
                        net_amount_ex_vat=Decimal(str(it["net_amount_ex_vat"])),
                        vat_rate=Decimal(str(it.get("vat_rate", "0.0100"))),
                        total_cost_amount=Decimal("0.00")
                    )
                    db.add(item)
                    db.flush()

                    # FEFO Tahsisi
                    allocs, item_cost, unalloc = allocate_sales_item_fefo(
                        db=db,
                        branch_id=p["branch_id"],
                        product_id=it["product_id"],
                        required_qty=Decimal(str(it["quantity"])),
                        sales_item_id=item.id,
                        event_uuid=ev.event_uuid,
                        sales_date=tx.transaction_time.date() if tx.transaction_time else None
                    )
                    item.total_cost_amount = item_cost
                    tx_cogs += item_cost

                tx.total_cost_amount = tx_cogs

            elif ev.event_type == "SPOILAGE_LOGGED":
                p = ev.payload
                loss = Decimal(str(p["quantity"])) * Decimal(str(p["unit_cost"]))
                loss = UnitConverter.round_currency(loss)
                sp = SpoilageRecord(
                    tenant_id=p["tenant_id"],
                    branch_id=p["branch_id"],
                    product_id=p["product_id"],
                    batch_id=p.get("batch_id"),
                    quantity=Decimal(str(p["quantity"])),
                    unit_cost=Decimal(str(p["unit_cost"])),
                    total_loss_amount=loss,
                    reason=p.get("reason", "SPOILAGE"),
                    is_prep_loss=False,
                    notes=p.get("notes")
                )
                db.add(sp)

            # İşlendi olarak kaydet
            proc = ProcessedEvent(
                event_uuid=ev.event_uuid,
                branch_id=request.branch_id,
                sequence_no=ev.sequence_no,
                event_type=ev.event_type
            )
            db.add(proc)

            # Şube son senkronizasyon zamanını güncelle
            branch = db.query(Branch).filter(Branch.id == request.branch_id).first()
            if branch:
                branch.last_sync_at = datetime.utcnow()
                branch.sync_status = "HEALTHY"

            db.commit()
            processed_count += 1
            results.append({"event_uuid": ev.event_uuid, "status": "SYNCED"})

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
        "results": results
    }


@router.post("/transactions/{transaction_uuid}/reconcile")
def reconcile_sales_transaction(
    transaction_uuid: str,
    tenant_id: str = Depends(get_current_tenant_id),
    current_user: AuthenticatedUser = Depends(require_roles(["ADMIN", "MANAGER"])),
    db: Session = Depends(get_db)
):
    """
    Offline/tahmini olarak gelen PENDING satış kaydını merkezde doğrular ve SETTLED yapar.
    """
    tx = db.query(SalesTransaction).filter(
        SalesTransaction.transaction_uuid == transaction_uuid,
        SalesTransaction.tenant_id == tenant_id
    ).first()
    if not tx:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Satış kaydı bulunamadı veya bu işletmeye ait değil."
        )
    if tx.status == "SETTLED":
        return {"status": "ALREADY_SETTLED", "transaction_uuid": transaction_uuid}

    tx.status = "SETTLED"
    tx.notes = f"Merkezde onaylandı ve kesinleşti (Onaylayan: {current_user.username})"

    audit = AuditLog(
        tenant_id=tenant_id,
        user_id=current_user.user_id,
        action="TRANSACTION_RECONCILED",
        entity_type="SalesTransaction",
        entity_id=tx.id,
        details={"transaction_uuid": transaction_uuid, "gross_amount": str(tx.gross_amount)}
    )
    db.add(audit)
    db.commit()
    return {"status": "SUCCESS", "transaction_uuid": transaction_uuid, "new_status": "SETTLED"}


@router.post("/upload/sales/preview")
def upload_sales_preview(
    file: UploadFile = File(...)
):
    """Excel veya CSV satış dosyasını okur, sütunları eşler ve önizleme sunar."""
    suffix = Path(file.filename).suffix.lower()
    if suffix not in [".xlsx", ".xls", ".csv"]:
        raise HTTPException(status_code=400, detail="Yalnızca .xlsx, .xls ve .csv dosyaları kabul edilir.")

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = Path(tmp.name)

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
    db: Session = Depends(get_db)
):
    """Önizlemesi onaylanan Excel/CSV dosyasını FEFO ile veritabanına işler."""
    branch = db.query(Branch).filter(Branch.id == branch_id, Branch.tenant_id == tenant_id).first()
    if not branch:
        raise HTTPException(status_code=404, detail="Belirtilen şube bulunamadı veya işletmenize ait değil.")

    suffix = Path(file.filename).suffix.lower()
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = Path(tmp.name)

    try:
        parsed = RetailExcelAdapter.parse_and_validate(tmp_path)
        commit_res = RetailExcelAdapter.commit_to_database(
            db=db,
            parsed_preview=parsed,
            tenant_id=tenant_id,
            branch_id=branch_id,
            imported_by="api_user"
        )
        return commit_res
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


@router.post("/sales/manual")
def create_manual_sale(
    req: ManualSaleTransactionRequest,
    tenant_id: str = Depends(get_current_tenant_id),
    db: Session = Depends(get_db)
):
    """PySide6 veya Web arayüzünden tekil manuel satış fişi kaydeder."""
    if req.tenant_id != tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Farklı bir işletme adına satış oluşturulamaz."
        )

    branch = db.query(Branch).filter(Branch.id == req.branch_id, Branch.tenant_id == tenant_id).first()
    if not branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Şube bulunamadı veya işletmenize ait değil."
        )
    # Mükerrer kontrolü
    existing = db.query(SalesTransaction).filter(
        SalesTransaction.transaction_uuid == req.transaction_uuid
    ).first()
    if existing:
        return {"status": "ALREADY_EXISTS", "transaction_id": existing.id}

    tx_gross = Decimal("0.00")
    tx_disc = Decimal("0.00")
    for it in req.items:
        g = UnitConverter.round_currency(it.quantity * it.unit_price_inc_vat)
        tx_gross += g
        tx_disc += it.discount_amount

    tx_net = tx_gross - tx_disc
    vat_rate = Decimal("0.0100")
    vat_amount = UnitConverter.round_currency(tx_net * vat_rate)
    net_ex_vat = tx_net - vat_amount

    tx = SalesTransaction(
        tenant_id=req.tenant_id,
        branch_id=req.branch_id,
        receipt_no=req.receipt_no,
        transaction_uuid=req.transaction_uuid,
        cashier_id=req.cashier_id,
        transaction_time=datetime.utcnow(),
        payment_method=req.payment_method,
        gross_amount=tx_gross,
        discount_amount=tx_disc,
        net_amount_ex_vat=net_ex_vat,
        vat_amount=vat_amount,
        total_cost_amount=Decimal("0.00"),
        status="COMPLETED",
        data_source="MANUAL_ENTRY"
    )
    db.add(tx)
    db.flush()

    total_cogs = Decimal("0.00")
    for it in req.items:
        line_gross = UnitConverter.round_currency(it.quantity * it.unit_price_inc_vat)
        line_net = line_gross - it.discount_amount

        item = SalesItem(
            transaction_id=tx.id,
            product_id=it.product_id,
            quantity=it.quantity,
            unit=it.unit,
            unit_price_inc_vat=it.unit_price_inc_vat,
            discount_amount=it.discount_amount,
            net_amount_ex_vat=line_net,
            vat_rate=vat_rate,
            total_cost_amount=Decimal("0.00")
        )
        db.add(item)
        db.flush()

        # FEFO
        allocs, cost, unalloc = allocate_sales_item_fefo(
            db=db,
            branch_id=req.branch_id,
            product_id=it.product_id,
            required_qty=it.quantity,
            sales_item_id=item.id,
            event_uuid=req.transaction_uuid,
            sales_date=tx.transaction_time.date() if tx.transaction_time else None
        )
        item.total_cost_amount = cost
        total_cogs += cost

    tx.total_cost_amount = total_cogs
    db.commit()

    return {
        "status": "COMPLETED",
        "transaction_id": tx.id,
        "receipt_no": tx.receipt_no,
        "gross_amount": tx.gross_amount,
        "net_amount_ex_vat": tx.net_amount_ex_vat,
        "total_cost_amount": tx.total_cost_amount
    }


@router.post("/spoilage")
def create_spoilage_record(
    req: SpoilageEntryRequest,
    tenant_id: str = Depends(get_current_tenant_id),
    db: Session = Depends(get_db)
):
    """Tezgâh firesi veya SKT zayiatı kaydeder."""
    if req.tenant_id != tenant_id:
        raise HTTPException(status_code=403, detail="Farklı bir işletme adına fire kaydı oluşturulamaz.")

    branch = db.query(Branch).filter(Branch.id == req.branch_id, Branch.tenant_id == tenant_id).first()
    if not branch:
        raise HTTPException(status_code=404, detail="Şube bulunamadı veya işletmenize ait değil.")

    loss = UnitConverter.round_currency(req.quantity * req.unit_cost)
    sp = SpoilageRecord(
        tenant_id=tenant_id,
        branch_id=req.branch_id,
        product_id=req.product_id,
        batch_id=req.batch_id,
        recorded_by_user_id=req.recorded_by,
        quantity=req.quantity,
        unit_cost=req.unit_cost,
        total_loss_amount=loss,
        reason=req.reason,
        is_prep_loss=False,
        notes=req.notes
    )
    db.add(sp)
    db.commit()
    return {"status": "SUCCESS", "spoilage_id": sp.id, "loss_amount": loss}


@router.post("/prep")
def create_cutting_prep(
    req: CuttingPrepRequest,
    tenant_id: str = Depends(get_current_tenant_id),
    db: Session = Depends(get_db)
):
    """Atomik kesim ve porsiyonlama işlemini çalıştırır."""
    if req.tenant_id != tenant_id:
        raise HTTPException(status_code=403, detail="Farklı bir işletme adına hazırlık kaydı oluşturulamaz.")

    branch = db.query(Branch).filter(Branch.id == req.branch_id, Branch.tenant_id == tenant_id).first()
    if not branch:
        raise HTTPException(status_code=404, detail="Şube bulunamadı veya işletmenize ait değil.")

    try:
        child_batch, prep_log = execute_cutting_prep(
            db=db,
            tenant_id=tenant_id,
            branch_id=req.branch_id,
            parent_batch_id=req.parent_batch_id,
            child_product_id=req.child_product_id,
            child_batch_code=req.child_batch_code,
            parent_consumed_qty=req.parent_consumed_qty,
            net_produced_qty=req.net_produced_qty,
            expiration_date=req.expiration_date,
            operator_user_id=req.operator_user_id
        )
        db.commit()
        return {
            "status": "SUCCESS",
            "child_batch_id": child_batch.id,
            "new_effective_unit_cost": child_batch.unit_cost_ex_vat,
            "prep_loss_qty": prep_log.prep_loss_qty
        }
    except CuttingPrepError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/branches")
def list_retail_branches(
    tenant_id: str = Depends(get_current_tenant_id),
    db: Session = Depends(get_db)
):
    """Şubeleri ve senkronizasyon durumlarını listeler."""
    branches = db.query(Branch).filter(
        Branch.tenant_id == tenant_id,
        Branch.is_active == True
    ).order_by(Branch.code.asc()).all()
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

