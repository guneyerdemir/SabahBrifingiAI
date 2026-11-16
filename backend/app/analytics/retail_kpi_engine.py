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
    ProductBatch, InventoryMovement, SalesTransaction, SalesItem,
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
    sales_date: Optional[date] = None
) -> Tuple[List[SalesItemBatchAllocation], Decimal, Decimal]:
    """
    Bir satış kalemi için şubedeki partilerden FEFO (İlk SKT'li İlk Çıkar) kuralına göre tahsis yapar.
    Gıda güvenliği ve yasal uyum gereği SKT'si geçmiş partiler (expiration_date < sales_date)
    kesinlikle satışa tahsis edilmez, karantinada tutulur.
    Döndürür: (tahsis_listesi, toplam_maliyet, karsilanamayan_adet)
    """
    req_qty = UnitConverter.to_decimal(required_qty)
    remaining_qty = req_qty
    total_cost = Decimal("0.00")
    allocations: List[SalesItemBatchAllocation] = []
    effective_sales_date = sales_date or date.today()

    # Aktif ve SKT'si dolmamış partileri SKT'ye göre (FEFO) sırala
    active_batches = db.query(ProductBatch).filter(
        ProductBatch.branch_id == branch_id,
        ProductBatch.product_id == product_id,
        ProductBatch.is_active == True,
        ProductBatch.current_quantity > Decimal("0.000"),
        ProductBatch.expiration_date >= effective_sales_date
    ).order_by(ProductBatch.expiration_date.asc(), ProductBatch.received_date.asc()).all()

    for batch in active_batches:
        if remaining_qty <= Decimal("0.000"):
            break

        avail_qty = batch.current_quantity
        if avail_qty <= Decimal("0.000"):
            continue

        if avail_qty >= remaining_qty:
            alloc_qty = remaining_qty
            batch.current_quantity = avail_qty - alloc_qty
            remaining_qty = Decimal("0.000")
        else:
            alloc_qty = avail_qty
            batch.current_quantity = Decimal("0.000")
            batch.is_active = False # Parti tükendi
            remaining_qty -= alloc_qty

        # Maliyet hesabı (ROUND_HALF_UP)
        line_cost = UnitConverter.round_currency(alloc_qty * batch.unit_cost_ex_vat)
        total_cost += line_cost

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

        # Deftere çıkış kaydı düş
        mv = InventoryMovement(
            tenant_id=batch.tenant_id,
            branch_id=branch_id,
            product_id=product_id,
            batch_id=batch.id,
            movement_type="SALE",
            quantity_in=Decimal("0.000"),
            quantity_out=alloc_qty,
            base_unit="KG",
            unit_cost=batch.unit_cost_ex_vat,
            total_cost=line_cost,
            source_type="SALES_ITEM",
            source_id=sales_item_id,
            event_uuid=event_uuid
        )
        db.add(mv)

    return allocations, total_cost, remaining_qty


def calculate_branch_daily_kpis(
    db: Session,
    branch_id: str,
    target_date: date
) -> Dict[str, Any]:
    """
    Belirli bir şube ve tarih için kesinleşmiş finansal ve perakende KPI'larını derler.
    """
    # 1. Satışlar
    sales = db.query(SalesTransaction).filter(
        SalesTransaction.branch_id == branch_id,
        func.date(SalesTransaction.transaction_time) == target_date,
        SalesTransaction.status.in_(["COMPLETED", "SETTLED"])
    ).all()

    total_gross = sum((s.gross_amount for s in sales), Decimal("0.00"))
    total_net_ex_vat = sum((s.net_amount_ex_vat for s in sales), Decimal("0.00"))
    total_vat = sum((s.vat_amount for s in sales), Decimal("0.00"))
    total_cogs = sum((s.total_cost_amount for s in sales), Decimal("0.00"))
    receipt_count = len(sales)
    avg_basket = (total_gross / Decimal(str(receipt_count))) if receipt_count > 0 else Decimal("0.00")
    avg_basket = UnitConverter.round_currency(avg_basket)

    sales_gross_profit, sales_margin_pct = calculate_sales_gross_profit(total_net_ex_vat, total_cogs)

    # 1.b. Offline/Bekleyen Kesinleşmemiş Satışlar (PENDING)
    pending_sales = db.query(SalesTransaction).filter(
        SalesTransaction.branch_id == branch_id,
        func.date(SalesTransaction.transaction_time) == target_date,
        SalesTransaction.status == "PENDING"
    ).all()
    pending_gross = sum((s.gross_amount for s in pending_sales), Decimal("0.00"))
    pending_count = len(pending_sales)

    # 2. Doğrudan Fire (Zayiat - Tezgâh firesi, bozulma, SKT aşımı)
    spoilages = db.query(SpoilageRecord).filter(
        SpoilageRecord.branch_id == branch_id,
        func.date(SpoilageRecord.created_at) == target_date,
        SpoilageRecord.is_prep_loss == False
    ).all()

    direct_spoilage_cost = sum((sp.total_loss_amount for sp in spoilages), Decimal("0.00"))
    direct_spoilage_rate = calculate_direct_spoilage_rate(direct_spoilage_cost, total_net_ex_vat)

    # 3. Operasyonel Brüt Kâr (Fire Sonrası)
    op_gross_profit, op_margin_pct = calculate_operational_gross_profit(
        sales_gross_profit, direct_spoilage_cost, total_net_ex_vat
    )

    # 4. Kesim / Hazırlık Kayıpları (Maliyete Yedirilenler - Bilgi Amaçlı)
    prep_logs = db.query(CuttingAndPrepLog).filter(
        CuttingAndPrepLog.branch_id == branch_id,
        func.date(CuttingAndPrepLog.operation_time) == target_date
    ).all()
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

