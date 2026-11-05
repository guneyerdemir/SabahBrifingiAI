"""
SabahBrifingiAI Retail Edition — Stok Hareket Defteri Doğrulama Motoru (Ledger Verifier)
inventory_movements tablosu ile product_batches bakiyelerini karşılaştırır;
matematiksel tutarlılığı (sum(in) - sum(out) == sum(batch.current_qty)) doğrular.
"""

from decimal import Decimal
from typing import Dict, List, Any
from sqlalchemy.orm import Session
from sqlalchemy import func

from backend.app.core.types import UnitConverter
from backend.app.models.retail import InventoryMovement, ProductBatch, Product


def verify_branch_inventory_ledger(db: Session, branch_id: str) -> Dict[str, Any]:
    """
    Şube bazında stok defteri mutabakatı yapar.
    Her ürün için: sum(quantity_in) - sum(quantity_out) == sum(current_quantity)
    """
    # 1. Hareket defterinden ürün bazında toplam giriş ve çıkışlar
    movement_totals = db.query(
        InventoryMovement.product_id,
        func.sum(InventoryMovement.quantity_in).label("total_in"),
        func.sum(InventoryMovement.quantity_out).label("total_out")
    ).filter(
        InventoryMovement.branch_id == branch_id
    ).group_by(InventoryMovement.product_id).all()

    ledger_map: Dict[str, Decimal] = {}
    for p_id, q_in, q_out in movement_totals:
        t_in = UnitConverter.to_decimal(q_in)
        t_out = UnitConverter.to_decimal(q_out)
        ledger_map[p_id] = t_in - t_out

    # 2. Parti tablosundan anlık mevcut stok toplamları
    batch_totals = db.query(
        ProductBatch.product_id,
        func.sum(ProductBatch.current_quantity).label("total_batch_qty")
    ).filter(
        ProductBatch.branch_id == branch_id
    ).group_by(ProductBatch.product_id).all()

    batch_map: Dict[str, Decimal] = {}
    for p_id, b_qty in batch_totals:
        batch_map[p_id] = UnitConverter.to_decimal(b_qty)

    # 3. Karşılaştır
    all_product_ids = set(ledger_map.keys()).union(set(batch_map.keys()))
    discrepancies: List[Dict[str, Any]] = []
    has_discrepancy = False

    for p_id in all_product_ids:
        l_bal = ledger_map.get(p_id, Decimal("0.000"))
        b_bal = batch_map.get(p_id, Decimal("0.000"))
        diff = l_bal - b_bal

        if abs(diff) > Decimal("0.000"):
            has_discrepancy = True
            prod = db.query(Product).filter(Product.id == p_id).first()
            p_name = prod.name if prod else "Bilinmeyen Ürün"
            discrepancies.append({
                "product_id": p_id,
                "product_name": p_name,
                "ledger_balance": l_bal,
                "batch_balance": b_bal,
                "discrepancy_qty": diff
            })

    return {
        "branch_id": branch_id,
        "is_consistent": not has_discrepancy,
        "status": "PERFECT_MATCH" if not has_discrepancy else "DISCREPANCY_DETECTED",
        "verified_products_count": len(all_product_ids),
        "discrepancies_count": len(discrepancies),
        "discrepancies": discrepancies
    }

