"""
SabahBrifingiAI Retail Edition — Perakende KPI ve FEFO Maliyet Motoru
Tüm hesaplamalar Python Decimal ile kuruşu kuruşuna yürütülür. Float kesinlikle kullanılmaz.
İki kârlılık göstergesi:
1. Satış Brüt Kârı = Net Satış (KDV Hariç) - SMM (FEFO)
2. Operasyonel Brüt Kâr = Satış Brüt Kârı - Doğrudan Fire Maliyeti
"""

from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Any, Optional, Tuple
from datetime import date, datetime

from sqlalchemy.orm import Session
from sqlalchemy import func, and_

from backend.app.core.types import UnitConverter
from backend.app.models.retail import (
    Branch, Product, ProductBatch, InventoryMovement, SalesTransaction, SalesItem,
    SalesItemBatchAllocation, SpoilageRecord, CuttingAndPrepLog
)


def calculate_sales_gross_profit(net_sales_ex_vat: Decimal, cogs: Decimal) -> Tuple[Decimal, Decimal]:
    """
    Satış Brüt Kârını ve Yüzde Marjını hesaplar.
    Döndürür: (brüt_kar_tl, brut_kar_marji_pct)
    """
    profit_tl = net_sales_ex_vat - cogs
    if net_sales_ex_vat > Decimal("0.00"):
        margin_pct = (profit_tl / net_sales_ex_vat) * Decimal("100.00")
        margin_pct = UnitConverter.round_currency(margin_pct)
    else:
        margin_pct = Decimal("0.00")
    return UnitConverter.round_currency(profit_tl), margin_pct


def calculate_operational_gross_profit(
    sales_gross_profit: Decimal,
    direct_spoilage_cost: Decimal,
    net_sales_ex_vat: Decimal
) -> Tuple[Decimal, Decimal]:
    """
    Fire Sonrası Operasyonel Brüt Kârı ve Marjını hesaplar.
    Döndürür: (operasyonel_kar_tl, operasyonel_kar_marji_pct)
    """
    op_profit_tl = sales_gross_profit - direct_spoilage_cost
    if net_sales_ex_vat > Decimal("0.00"):
        margin_pct = (op_profit_tl / net_sales_ex_vat) * Decimal("100.00")
        margin_pct = UnitConverter.round_currency(margin_pct)
    else:
        margin_pct = Decimal("0.00")
    return UnitConverter.round_currency(op_profit_tl), margin_pct


def calculate_direct_spoilage_rate(direct_spoilage_cost: Decimal, net_sales_ex_vat: Decimal) -> Decimal:
    """
    Doğrudan Fire Oranını (%) hesaplar: (Doğrudan Fire / Net Satış) * 100
    """
    if net_sales_ex_vat > Decimal("0.00"):
        rate = (direct_spoilage_cost / net_sales_ex_vat) * Decimal("100.00")
        return UnitConverter.round_currency(rate)
    return Decimal("0.00")


def allocate_sales_item_fefo(
    db: Session,
    branch_id: str,
    product_id: str,
    required_qty: Decimal,
    sales_item_id: str,
    event_uuid: Optional[str] = None,
    sales_date: Optional[date] = None,
    tenant_id: Optional[str] = None,
    unit: Optional[str] = None,
    pack_multiplier: Optional[Decimal] = None
) -> Tuple[List[SalesItemBatchAllocation], Decimal, Decimal]:
    """
    Bir satış kalemi için şubedeki partilerden FEFO (İlk SKT'li İlk Çıkar) kuralına göre tahsis yapar.
    Güvenlik ve veri bütünlüğü kuralları:
    1. Gıda güvenliği gereği SKT'si geçmiş partiler (expiration_date < sales_date) asla tahsis edilmez.
    2. Tenant ve şube izolasyonu tüm parti sorgularında zorunlu kılınır.
    3. Aynı `sales_item_id` için mükerrer tahsis engellenir (idempotent koruma).
    4. PostgreSQL üzerinde `with_for_update()` satır kilidi ile eşzamanlı mükerrer tahsis önlenir.
    5. Birim dönüşümü (KG/GR/ADET/PAKET/KOLİ) ürünün taban birimine göre merkezi `UnitConverter` ile yapılır.
    Döndürür: (tahsis_listesi, toplam_maliyet, karsilanamayan_miktar)
    """
    # Ürün ve kiracı doğrulaması
    product = db.query(Product).filter(Product.id == product_id).first()
    effective_tenant_id = tenant_id
    if not effective_tenant_id:
        branch = db.query(Branch).filter(Branch.id == branch_id).first()
        if branch:
            effective_tenant_id = branch.tenant_id
        elif product:
            effective_tenant_id = product.tenant_id

    base_unit = (product.unit or "KG").upper().strip() if product else "KG"

    # Birim normalizasyonu (örn: GR -> KG, PAKET/KOLI -> taban birim)
    if unit is not None:
        norm_qty, norm_unit = UnitConverter.validate_and_normalize(
            quantity=required_qty,
            unit=unit,
            pack_multiplier=pack_multiplier,
            pack_base_unit=base_unit
        )
        req_qty = UnitConverter.round_quantity(norm_qty)
        base_unit = norm_unit
    else:
        req_qty = UnitConverter.round_quantity(UnitConverter.to_decimal(required_qty))
        if req_qty <= Decimal("0.000"):
            raise ValueError("Tahsis miktarı sıfır veya negatif olamaz.")

    # Mükerrer tahsis engeli: Aynı sales_item_id daha önce tahsis edilmişse tekrar stok düşme
    existing_allocs = db.query(SalesItemBatchAllocation).filter(
        SalesItemBatchAllocation.sales_item_id == sales_item_id
    ).all()
    if existing_allocs:
        already_allocated = sum((a.allocated_quantity for a in existing_allocs), Decimal("0.000"))
        existing_cost = sum((a.total_cost for a in existing_allocs), Decimal("0.00"))
        unallocated = max(Decimal("0.000"), req_qty - already_allocated)
        return existing_allocs, UnitConverter.round_currency(existing_cost), UnitConverter.round_quantity(unallocated)

    remaining_qty = req_qty
    total_cost = Decimal("0.00")
    allocations: List[SalesItemBatchAllocation] = []
    effective_sales_date = sales_date or date.today()

    # Aktif ve SKT'si dolmamış partileri tenant + şube izolasyonlu olarak SKT'ye göre (FEFO) sırala
    batch_query = db.query(ProductBatch).filter(
        ProductBatch.branch_id == branch_id,
        ProductBatch.product_id == product_id,
        ProductBatch.is_active == True,
        ProductBatch.current_quantity > Decimal("0.000"),
        ProductBatch.expiration_date >= effective_sales_date
    )
    if effective_tenant_id:
        batch_query = batch_query.filter(ProductBatch.tenant_id == effective_tenant_id)

    batch_query = batch_query.order_by(
        ProductBatch.expiration_date.asc(),
        ProductBatch.received_date.asc(),
        ProductBatch.id.asc()
    )

    # PostgreSQL vb. çok kullanıcılı motorlarda eşzamanlı tahsis kilidi uygula
    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    if dialect_name != "sqlite":
        batch_query = batch_query.with_for_update()

    active_batches = batch_query.all()

    for batch in active_batches:
        if remaining_qty <= Decimal("0.000"):
            break

        avail_qty = UnitConverter.to_decimal(batch.current_quantity)
        if avail_qty <= Decimal("0.000"):
            continue

        if avail_qty >= remaining_qty:
            alloc_qty = remaining_qty
            batch.current_quantity = UnitConverter.round_quantity(avail_qty - alloc_qty)
            if batch.current_quantity <= Decimal("0.000"):
                batch.current_quantity = Decimal("0.000")
                batch.is_active = False
            remaining_qty = Decimal("0.000")
        else:
            alloc_qty = avail_qty
            batch.current_quantity = Decimal("0.000")
            batch.is_active = False  # Parti tükendi
            remaining_qty = UnitConverter.round_quantity(remaining_qty - alloc_qty)

        # Maliyet hesabı (ROUND_HALF_UP)
        line_cost = UnitConverter.round_currency(alloc_qty * batch.unit_cost_ex_vat)
        total_cost = UnitConverter.round_currency(total_cost + line_cost)

        alloc = SalesItemBatchAllocation(
            sales_item_id=sales_item_id,
            batch_id=batch.id,
            allocated_quantity=alloc_qty,
            unit_cost=batch.unit_cost_ex_vat,
            total_cost=line_cost,
            allocation_method="FEFO_AUTO"
        )
        db.add(alloc)
        allocations.append(alloc)

        # Deftere değişmez (append-only) çıkış kaydı düş
        mv = InventoryMovement(
            tenant_id=batch.tenant_id,
            branch_id=branch_id,
            product_id=product_id,
            batch_id=batch.id,
            movement_type="SALE",
            quantity_in=Decimal("0.000"),
            quantity_out=alloc_qty,
            base_unit=base_unit,
            unit_cost=batch.unit_cost_ex_vat,
            total_cost=line_cost,
            source_type="SALES_ITEM",
            source_id=sales_item_id,
            event_uuid=event_uuid
        )
        db.add(mv)

    db.flush()
    return allocations, total_cost, UnitConverter.round_quantity(remaining_qty)


def reverse_sales_item_allocation(
    db: Session,
    sales_item_id: str,
    reason: str = "Satış iptali / iade ters hareketi",
    event_uuid: Optional[str] = None,
    created_by: Optional[str] = None
) -> Dict[str, Any]:
    """
    İptal veya iade durumunda geçmiş stok hareketlerini SİLMEDEN değişmez (append-only)
    ters kayıt (RETURN_REVERSAL) oluşturarak ilgili partilere stok iadesi yapar.
    Aynı sales_item_id için ikinci kez ters kayıt oluşturulmasını idempotent olarak engeller.
    """
    existing_reversals = db.query(InventoryMovement).filter(
        InventoryMovement.movement_type == "RETURN_REVERSAL",
        InventoryMovement.source_type == "SALES_ITEM_REVERSAL",
        InventoryMovement.source_id == sales_item_id
    ).all()
    if existing_reversals:
        return {
            "status": "ALREADY_REVERSED",
            "sales_item_id": sales_item_id,
            "reversed_quantity": sum((m.quantity_in for m in existing_reversals), Decimal("0.000")),
            "reversed_cost": sum((m.total_cost for m in existing_reversals), Decimal("0.00")),
            "movements_created": 0
        }

    allocations = db.query(SalesItemBatchAllocation).filter(
        SalesItemBatchAllocation.sales_item_id == sales_item_id
    ).all()
    if not allocations:
        return {
            "status": "NO_ALLOCATION_FOUND",
            "sales_item_id": sales_item_id,
            "reversed_quantity": Decimal("0.000"),
            "reversed_cost": Decimal("0.00"),
            "movements_created": 0
        }

    total_reversed_qty = Decimal("0.000")
    total_reversed_cost = Decimal("0.00")
    created_count = 0

    for alloc in allocations:
        batch = db.query(ProductBatch).filter(ProductBatch.id == alloc.batch_id).first()
        if not batch:
            continue

        product = db.query(Product).filter(Product.id == batch.product_id).first()
        base_unit = (product.unit or "KG").upper().strip() if product else "KG"

        qty = UnitConverter.round_quantity(UnitConverter.to_decimal(alloc.allocated_quantity))
        cost = UnitConverter.round_currency(UnitConverter.to_decimal(alloc.total_cost))

        batch.current_quantity = UnitConverter.round_quantity(
            UnitConverter.to_decimal(batch.current_quantity) + qty
        )
        if batch.current_quantity > Decimal("0.000"):
            batch.is_active = True

        rev_mv = InventoryMovement(
            tenant_id=batch.tenant_id,
            branch_id=batch.branch_id,
            product_id=batch.product_id,
            batch_id=batch.id,
            movement_type="RETURN_REVERSAL",
            quantity_in=qty,
            quantity_out=Decimal("0.000"),
            base_unit=base_unit,
            unit_cost=alloc.unit_cost,
            total_cost=cost,
            source_type="SALES_ITEM_REVERSAL",
            source_id=sales_item_id,
            event_uuid=event_uuid,
            created_by=created_by
        )
        db.add(rev_mv)
        total_reversed_qty += qty
        total_reversed_cost += cost
        created_count += 1

    db.flush()
    return {
        "status": "REVERSED",
        "sales_item_id": sales_item_id,
        "reversed_quantity": UnitConverter.round_quantity(total_reversed_qty),
        "reversed_cost": UnitConverter.round_currency(total_reversed_cost),
        "movements_created": created_count
    }


def record_stock_count_variance(
    db: Session,
    tenant_id: str,
    branch_id: str,
    batch_id: str,
    counted_qty: Decimal,
    counted_unit: Optional[str] = None,
    count_reference: str = "STOCK_COUNT",
    notes: Optional[str] = None,
    created_by: Optional[str] = None
) -> Dict[str, Any]:
    """
    Fiziksel stok sayım farkını değişmez defter (COUNT_ADJUSTMENT) hareketi olarak kaydeder.
    Geçmiş hareketleri silmez; yalnızca fark kadar giriş/çıkış hareketi ekler ve parti bakiyesini günceller.
    """
    batch = db.query(ProductBatch).filter(
        ProductBatch.id == batch_id,
        ProductBatch.tenant_id == tenant_id,
        ProductBatch.branch_id == branch_id
    ).first()
    if not batch:
        raise ValueError(f"Parti bulunamadı veya tenant/şube ile eşleşmiyor: {batch_id}")

    product = db.query(Product).filter(Product.id == batch.product_id).first()
    base_unit = (product.unit or "KG").upper().strip() if product else "KG"

    counted_dec = UnitConverter.to_decimal(counted_qty)
    if counted_dec < Decimal("0.000"):
        raise ValueError("Sayım miktarı negatif olamaz.")

    if counted_unit is not None and counted_dec > Decimal("0.000"):
        norm_counted, base_unit = UnitConverter.validate_and_normalize(
            quantity=counted_dec,
            unit=counted_unit,
            pack_base_unit=base_unit
        )
        norm_counted = UnitConverter.round_quantity(norm_counted)
    else:
        norm_counted = UnitConverter.round_quantity(counted_dec)

    previous_qty = UnitConverter.round_quantity(UnitConverter.to_decimal(batch.current_quantity))
    variance = UnitConverter.round_quantity(norm_counted - previous_qty)

    if variance == Decimal("0.000"):
        return {
            "status": "NO_VARIANCE",
            "batch_id": batch.id,
            "previous_quantity": previous_qty,
            "counted_quantity": norm_counted,
            "variance_quantity": Decimal("0.000"),
            "variance_cost": Decimal("0.00")
        }

    qty_in = variance if variance > Decimal("0.000") else Decimal("0.000")
    qty_out = abs(variance) if variance < Decimal("0.000") else Decimal("0.000")
    variance_cost = UnitConverter.round_currency(abs(variance) * batch.unit_cost_ex_vat)

    batch.current_quantity = norm_counted
    batch.is_active = norm_counted > Decimal("0.000")

    adj_mv = InventoryMovement(
        tenant_id=batch.tenant_id,
        branch_id=batch.branch_id,
        product_id=batch.product_id,
        batch_id=batch.id,
        movement_type="COUNT_ADJUSTMENT",
        quantity_in=qty_in,
        quantity_out=qty_out,
        base_unit=base_unit,
        unit_cost=batch.unit_cost_ex_vat,
        total_cost=variance_cost,
        source_type="STOCK_COUNT",
        source_id=count_reference,
        created_by=created_by
    )
    db.add(adj_mv)
    db.flush()

    return {
        "status": "ADJUSTED",
        "batch_id": batch.id,
        "previous_quantity": previous_qty,
        "counted_quantity": norm_counted,
        "variance_quantity": variance,
        "variance_cost": variance_cost,
        "base_unit": base_unit
    }


def calculate_branch_daily_kpis(
    db: Session,
    branch_id: str,
    target_date: date,
    tenant_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Belirli bir şube ve tarih için kesinleşmiş finansal ve perakende KPI'larını derler.
    `tenant_id` verildiğinde tüm sorgularda çift katmanlı kiracı izolasyonu uygular.
    """
    # 1. Satışlar
    sales_q = db.query(SalesTransaction).filter(
        SalesTransaction.branch_id == branch_id,
        func.date(SalesTransaction.transaction_time) == target_date,
        SalesTransaction.status.in_(["COMPLETED", "SETTLED"])
    )
    if tenant_id:
        sales_q = sales_q.filter(SalesTransaction.tenant_id == tenant_id)
    sales = sales_q.all()

    total_gross = sum((s.gross_amount for s in sales), Decimal("0.00"))
    total_net_ex_vat = sum((s.net_amount_ex_vat for s in sales), Decimal("0.00"))
    total_vat = sum((s.vat_amount for s in sales), Decimal("0.00"))
    total_cogs = sum((s.total_cost_amount for s in sales), Decimal("0.00"))
    receipt_count = len(sales)
    avg_basket = (total_gross / Decimal(str(receipt_count))) if receipt_count > 0 else Decimal("0.00")
    avg_basket = UnitConverter.round_currency(avg_basket)

    sales_gross_profit, sales_margin_pct = calculate_sales_gross_profit(total_net_ex_vat, total_cogs)

    # 1.b. Offline/Bekleyen Kesinleşmemiş Satışlar (PENDING) ve Mutabakat Gerektirenler (RECONCILIATION_REQ)
    pending_q = db.query(SalesTransaction).filter(
        SalesTransaction.branch_id == branch_id,
        func.date(SalesTransaction.transaction_time) == target_date,
        SalesTransaction.status == "PENDING"
    )
    recon_q = db.query(SalesTransaction).filter(
        SalesTransaction.branch_id == branch_id,
        func.date(SalesTransaction.transaction_time) == target_date,
        SalesTransaction.status == "RECONCILIATION_REQ"
    )
    if tenant_id:
        pending_q = pending_q.filter(SalesTransaction.tenant_id == tenant_id)
        recon_q = recon_q.filter(SalesTransaction.tenant_id == tenant_id)
    pending_sales = pending_q.all()
    recon_sales = recon_q.all()
    pending_gross = sum((s.gross_amount for s in pending_sales), Decimal("0.00"))
    pending_count = len(pending_sales)
    recon_count = len(recon_sales)
    recon_gross = sum((s.gross_amount for s in recon_sales), Decimal("0.00"))
    recon_net_ex_vat = sum((s.net_amount_ex_vat for s in recon_sales), Decimal("0.00"))
    total_reported_gross = total_gross + recon_gross
    total_reported_count = receipt_count + recon_count

    # 2. Doğrudan Fire (Zayiat - Tezgâh firesi, bozulma, SKT aşımı)
    spoilage_q = db.query(SpoilageRecord).filter(
        SpoilageRecord.branch_id == branch_id,
        func.date(SpoilageRecord.created_at) == target_date,
        SpoilageRecord.is_prep_loss == False
    )
    if tenant_id:
        spoilage_q = spoilage_q.filter(SpoilageRecord.tenant_id == tenant_id)
    spoilages = spoilage_q.all()

    direct_spoilage_cost = sum((sp.total_loss_amount for sp in spoilages), Decimal("0.00"))
    direct_spoilage_rate = calculate_direct_spoilage_rate(direct_spoilage_cost, total_net_ex_vat)

    # 3. Operasyonel Brüt Kâr (Fire Sonrası)
    op_gross_profit, op_margin_pct = calculate_operational_gross_profit(
        sales_gross_profit, direct_spoilage_cost, total_net_ex_vat
    )

    # 4. Kesim / Hazırlık Kayıpları (Maliyete Yedirilenler - Bilgi Amaçlı)
    prep_q = db.query(CuttingAndPrepLog).filter(
        CuttingAndPrepLog.branch_id == branch_id,
        func.date(CuttingAndPrepLog.operation_time) == target_date
    )
    if tenant_id:
        prep_q = prep_q.filter(CuttingAndPrepLog.tenant_id == tenant_id)
    prep_logs = prep_q.all()
    prep_loss_cost = sum((p.prep_loss_qty * p.parent_unit_cost for p in prep_logs), Decimal("0.00"))
    prep_loss_cost = UnitConverter.round_currency(prep_loss_cost)

    return {
        "branch_id": branch_id,
        "target_date": target_date.isoformat(),
        # Karar Destek Metrikleri Standardı (ve geriye dönük uyumluluk anahtarları)
        "transaction_count": receipt_count,
        "receipt_count": receipt_count,
        "pending_transaction_count": pending_count,
        "pending_receipt_count": pending_count,
        "reconciliation_required_count": recon_count,
        "reconciliation_gross_turnover": recon_gross,
        "reconciliation_gross_turnover_formatted": UnitConverter.format_currency_tr(recon_gross),
        "reconciliation_net_sales_ex_vat": recon_net_ex_vat,
        "total_reported_gross_turnover": total_reported_gross,
        "total_reported_transaction_count": total_reported_count,
        "pending_gross_turnover": pending_gross,
        "gross_turnover": total_gross,
        "gross_turnover_formatted": UnitConverter.format_currency_tr(total_gross),
        "net_sales_ex_vat": total_net_ex_vat,
        "net_sales_ex_vat_formatted": UnitConverter.format_currency_tr(total_net_ex_vat),
        "vat_amount": total_vat,
        "average_transaction_amount": avg_basket,
        "average_transaction_amount_formatted": UnitConverter.format_currency_tr(avg_basket),
        "average_basket_size": avg_basket,
        "cogs_fefo": total_cogs,
        "sales_gross_profit": sales_gross_profit,
        "sales_gross_margin_pct": sales_margin_pct,
        "direct_spoilage_cost": direct_spoilage_cost,
        "direct_spoilage_rate_pct": direct_spoilage_rate,
        "operational_gross_profit": op_gross_profit,
        "operational_gross_margin_pct": op_margin_pct,
        "prep_loss_capitalized_cost": prep_loss_cost
    }

