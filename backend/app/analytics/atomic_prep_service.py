"""
SabahBrifingiAI Retail Edition — Atomik Kesim ve Hazırlık Servisi
Tek bir veritabanı transaction'ında ana partiyi tüketir, yeni partiyi oluşturur,
kesim firesinin maliyetini net satılabilir ürüne dağıtır ve denetim izini oluşturur.
"""

from decimal import Decimal
from datetime import date, datetime
from typing import Optional, Tuple
from sqlalchemy.orm import Session

from backend.app.core.types import UnitConverter
from backend.app.models.retail import (
    ProductBatch, InventoryMovement, CuttingAndPrepLog, AuditLog, Product
)


class CuttingPrepError(ValueError):
    """Kesim ve hazırlık işleminde iş mantığı hatası."""
    pass


def execute_cutting_prep(
    db: Session,
    tenant_id: str,
    branch_id: str,
    parent_batch_id: str,
    child_product_id: str,
    child_batch_code: str,
    parent_consumed_qty: Decimal,
    net_produced_qty: Decimal,
    expiration_date: date,
    operator_user_id: Optional[str] = None
) -> Tuple[ProductBatch, CuttingAndPrepLog]:
    """
    Atomik Kesim ve Porsiyonlama İşlemi.
    1. Ana parti stoğu tüketilir.
    2. Yeni çocuk parti oluşturulur.
    3. Ana partinin tüketilen toplam maliyeti net üretilen ürüne aktarılır (effective unit cost).
    4. Deftere PREP_CONSUMPTION ve PREP_OUTPUT hareketleri yazılır.
    5. Hazırlık firesi operasyonel fireye aktarılmaz, bilgi olarak kaydedilir.
    """
    consumed_qty = UnitConverter.to_decimal(parent_consumed_qty)
    produced_qty = UnitConverter.to_decimal(net_produced_qty)

    if consumed_qty <= Decimal("0.000"):
        raise CuttingPrepError("Tüketilen ana ürün miktarı sıfırdan büyük olmalıdır.")
    if produced_qty <= Decimal("0.000"):
        raise CuttingPrepError("Net üretilen ürün miktarı sıfırdan büyük olmalıdır.")
    if produced_qty > consumed_qty:
        raise CuttingPrepError(f"Net üretilen miktar ({produced_qty}) tüketilen miktardan ({consumed_qty}) fazla olamaz.")

    # 1. Ana Partiyi Bul ve Stok Yeterliliğini Doğrula
    parent_batch = db.query(ProductBatch).filter(
        ProductBatch.id == parent_batch_id,
        ProductBatch.branch_id == branch_id,
        ProductBatch.is_active == True
    ).with_for_update().first()

    if not parent_batch:
        raise CuttingPrepError(f"Aktif ana parti bulunamadı: {parent_batch_id}")

    if parent_batch.current_quantity < consumed_qty:
        raise CuttingPrepError(
            f"Yetersiz ana parti stoğu. Mevcut: {parent_batch.current_quantity}, Talep edilen: {consumed_qty}"
        )

    # 2. Maliyet Dağıtımı Hesaplaması
    # Toplam tüketim maliyeti = Tüketilen miktar * Ana parti alış maliyeti
    parent_cost_total = UnitConverter.round_currency(consumed_qty * parent_batch.unit_cost_ex_vat)
    
    # Yeni birim maliyet = Toplam tüketim maliyeti / Net üretilen miktar (4 basamak hassasiyet)
    new_effective_cost = UnitConverter.round_unit_cost(parent_cost_total / produced_qty)
    prep_loss_qty = consumed_qty - produced_qty

    # 3. Ana Partiyi Güncelle
    parent_batch.current_quantity -= consumed_qty
    if parent_batch.current_quantity == Decimal("0.000"):
        parent_batch.is_active = False

    # 4. Yeni Çocuk Partiyi Oluştur
    child_batch = ProductBatch(
        tenant_id=tenant_id,
        branch_id=branch_id,
        product_id=child_product_id,
        batch_code=child_batch_code,
        expiration_date=expiration_date,
        received_date=date.today(),
        initial_quantity=produced_qty,
        current_quantity=produced_qty,
        unit_cost_ex_vat=new_effective_cost,
        is_active=True
    )
    db.add(child_batch)
    db.flush()

    # 5. Çift Taraflı Stok Defteri (InventoryMovements)
    # A) Tüketim Hareketi
    mv_consume = InventoryMovement(
        tenant_id=tenant_id,
        branch_id=branch_id,
        product_id=parent_batch.product_id,
        batch_id=parent_batch.id,
        movement_type="PREP_CONSUMPTION",
        quantity_in=Decimal("0.000"),
        quantity_out=consumed_qty,
        base_unit="KG",
        unit_cost=parent_batch.unit_cost_ex_vat,
        total_cost=parent_cost_total,
        source_type="CUTTING_AND_PREP_LOG",
        source_id=parent_batch.id,
        created_by=operator_user_id
    )
    db.add(mv_consume)

    # B) Çıktı / Üretim Hareketi
    mv_output = InventoryMovement(
        tenant_id=tenant_id,
        branch_id=branch_id,
        product_id=child_product_id,
        batch_id=child_batch.id,
        movement_type="PREP_OUTPUT",
        quantity_in=produced_qty,
        quantity_out=Decimal("0.000"),
        base_unit="KG",
        unit_cost=new_effective_cost,
        total_cost=parent_cost_total,
        source_type="CUTTING_AND_PREP_LOG",
        source_id=child_batch.id,
        created_by=operator_user_id
    )
    db.add(mv_output)

    # 6. Hazırlık ve Kesim Günlüğü (Bilgi Amaçlı Kayıt)
    prep_log = CuttingAndPrepLog(
        tenant_id=tenant_id,
        branch_id=branch_id,
        parent_product_id=parent_batch.product_id,
        parent_batch_id=parent_batch.id,
        parent_consumed_qty=consumed_qty,
        parent_unit_cost=parent_batch.unit_cost_ex_vat,
        child_product_id=child_product_id,
        child_batch_id=child_batch.id,
        net_produced_qty=produced_qty,
        prep_loss_qty=prep_loss_qty,
        new_effective_unit_cost=new_effective_cost,
        operator_user_id=operator_user_id
    )
    db.add(prep_log)
    db.flush()

    # 7. Denetim İzi (AuditLog)
    audit = AuditLog(
        tenant_id=tenant_id,
        branch_id=branch_id,
        user_id=operator_user_id,
        action="INSERT",
        entity_type="CUTTING_AND_PREP_LOG",
        entity_id=prep_log.id,
        reason=f"{consumed_qty} kg ana blok açıldı. {produced_qty} kg net porsiyon elde edildi, {prep_loss_qty} kg kabuk firesi maliyete yüklendi."
    )
    db.add(audit)

    return child_batch, prep_log

