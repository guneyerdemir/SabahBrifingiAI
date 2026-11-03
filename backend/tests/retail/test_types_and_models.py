"""
SabahBrifingiAI Retail Edition — Paket 1 Birim ve Model Doğrulama Testleri
PreciseDecimal, UnitConverter ve Perakende Tablo İlişkilerini test eder.
"""

import pytest
from decimal import Decimal
from datetime import date, datetime
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.models.base import Base
from backend.app.core.types import PreciseDecimal, UnitConverter, UnitType, InvalidUnitQuantityError
from backend.app.models.retail import (
    RetailTenant, Branch, RetailUser, VatRate, ProductCategory, Product,
    ProductBatch, InventoryMovement, SalesTransaction, SalesItem,
    SalesItemBatchAllocation, SpoilageRecord, CuttingAndPrepLog,
    StockTransfer, StockTransferItem, StockCount, StockCountItem,
    OutboxEvent, ProcessedEvent, AuditLog
)


@pytest.fixture(scope="function")
def mem_db():
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


def test_unit_converter_kg_gr():
    # 500 GR -> 0.500 KG
    qty, base_unit = UnitConverter.validate_and_normalize(500, "GR")
    assert qty == Decimal("0.500")
    assert base_unit == "KG"

    # 1.345 KG -> 1.345 KG
    qty2, base_unit2 = UnitConverter.validate_and_normalize("1.345", UnitType.KG)
    assert qty2 == Decimal("1.345")
    assert base_unit2 == "KG"


def test_unit_converter_adet_strict_integer():
    # 3 ADET -> Geçerli
    qty, base_unit = UnitConverter.validate_and_normalize(3, "ADET")
    assert qty == Decimal("3")
    assert base_unit == "ADET"

    # 1.5 ADET -> Hata fırlatmalı (Kesirli adet satışı imkansızdır)
    with pytest.raises(InvalidUnitQuantityError):
        UnitConverter.validate_and_normalize("1.5", "ADET")


def test_unit_converter_paket_multiplier():
    # 3 Paket (Her paket 0.200 kg) -> 0.600 KG
    qty, base_unit = UnitConverter.validate_and_normalize(
        quantity=3, unit="PAKET", pack_multiplier="0.200", pack_base_unit="KG"
    )
    assert qty == Decimal("0.600")
    assert base_unit == "KG"

    # Multiplier verilmezse tam sayı paket olarak kabul edilir
    qty_p, base_p = UnitConverter.validate_and_normalize(quantity=2, unit="PAKET")
    assert qty_p == Decimal("2")
    assert base_p == "PAKET"

    # Kesirli paket satılamaz (örn: 2.5 paket)
    with pytest.raises(InvalidUnitQuantityError):
        UnitConverter.validate_and_normalize(quantity="2.5", unit="PAKET")


def test_rounding_standards():
    # ROUND_HALF_UP Para Yuvarlama: 10.255 -> 10.26 TL, 10.254 -> 10.25 TL
    assert UnitConverter.round_currency(Decimal("10.255")) == Decimal("10.26")
    assert UnitConverter.round_currency(Decimal("10.254")) == Decimal("10.25")

    # Miktar Yuvarlama: 1.2345 -> 1.235 KG
    assert UnitConverter.round_quantity(Decimal("1.2345")) == Decimal("1.235")

    # Birim Maliyet Yuvarlama (4 basamak): 326.08696 -> 326.0870
    assert UnitConverter.round_unit_cost(Decimal("326.08696")) == Decimal("326.0870")


def test_retail_models_creation_and_decimal_retrieval(mem_db):
    session = mem_db

    # 1. Tenant & Branch
    tenant = RetailTenant(code="TENANT_1", name="Gourmet Şarküteri A.Ş.")
    session.add(tenant)
    session.flush()

    branch = Branch(
        tenant_id=tenant.id,
        code="SUBE_KDK",
        name="Kadıköy Şubesi",
        square_meters=Decimal("145.50"),
        target_daily_turnover=Decimal("50000.00")
    )
    session.add(branch)
    session.flush()

    # 2. KDV & Kategori
    vat = VatRate(name="Temel Şarküteri", rate=Decimal("0.0100"))
    session.add(vat)
    session.flush()

    cat = ProductCategory(tenant_id=tenant.id, code="PEYNIR", name="Peynir Çeşitleri")
    session.add(cat)
    session.flush()

    # 3. Ürün
    product = Product(
        tenant_id=tenant.id,
        category_id=cat.id,
        vat_rate_id=vat.id,
        barcode="8690001000111",
        sku_code="P-KASAR-01",
        name="Trakya Eski Kaşar",
        unit="KG",
        is_weighted=True,
        min_stock_level=Decimal("10.000"),
        max_stock_level=Decimal("80.000")
    )
    session.add(product)
    session.flush()

    # 4. Parti (ProductBatch)
    batch = ProductBatch(
        tenant_id=tenant.id,
        branch_id=branch.id,
        product_id=product.id,
        batch_code="LOT-202611-01",
        expiration_date=date(2026, 12, 1),
        initial_quantity=Decimal("20.000"),
        current_quantity=Decimal("20.000"),
        unit_cost_ex_vat=Decimal("285.5000")
    )
    session.add(batch)
    session.flush()

    # 5. Satış ve Çok Partili Tahsis
    tx = SalesTransaction(
        tenant_id=tenant.id,
        branch_id=branch.id,
        receipt_no="FIS-2026-0001",
        transaction_uuid="550e8400-e29b-41d4-a716-446655440001",
        gross_amount=Decimal("450.00"),
        discount_amount=Decimal("0.00"),
        net_amount_ex_vat=Decimal("445.54"),
        vat_amount=Decimal("4.46"),
        total_cost_amount=Decimal("285.50"),
        status="COMPLETED",
        data_source="MANUAL_ENTRY"
    )
    session.add(tx)
    session.flush()

    item = SalesItem(
        transaction_id=tx.id,
        product_id=product.id,
        quantity=Decimal("1.000"),
        unit="KG",
        unit_price_inc_vat=Decimal("450.0000"),
        net_amount_ex_vat=Decimal("445.54"),
        vat_rate=Decimal("0.0100"),
        total_cost_amount=Decimal("285.50")
    )
    session.add(item)
    session.flush()

    alloc = SalesItemBatchAllocation(
        sales_item_id=item.id,
        batch_id=batch.id,
        allocated_quantity=Decimal("1.000"),
        unit_cost=Decimal("285.5000"),
        total_cost=Decimal("285.50"),
        allocation_method="FEFO_AUTO"
    )
    session.add(alloc)
    session.flush()

    # 6. Stok Hareketi (InventoryMovement)
    movement = InventoryMovement(
        tenant_id=tenant.id,
        branch_id=branch.id,
        product_id=product.id,
        batch_id=batch.id,
        movement_type="SALE",
        quantity_in=Decimal("0.000"),
        quantity_out=Decimal("1.000"),
        base_unit="KG",
        unit_cost=Decimal("285.5000"),
        total_cost=Decimal("285.50"),
        source_type="SALES_TRANSACTION",
        source_id=tx.id,
        event_uuid=tx.transaction_uuid
    )
    session.add(movement)

    # 7. Fire Kaydı (SpoilageRecord)
    spoilage = SpoilageRecord(
        tenant_id=tenant.id,
        branch_id=branch.id,
        product_id=product.id,
        batch_id=batch.id,
        quantity=Decimal("0.250"),
        unit_cost=Decimal("285.5000"),
        total_loss_amount=Decimal("71.38"),
        reason="SPOILAGE",
        is_prep_loss=False
    )
    session.add(spoilage)
    session.flush()

    # 8. Denetim İzi (AuditLog)
    audit = AuditLog(
        tenant_id=tenant.id,
        branch_id=branch.id,
        action="INSERT",
        entity_type="SPOILAGE_RECORD",
        entity_id=spoilage.id,
        reason="Tezgâhta kuruma ve küflenme tespiti"
    )
    session.add(audit)

    session.commit()

    # Verileri sorgula ve Decimal türlerinin kesinliğini teyit et
    saved_batch = session.query(ProductBatch).filter_by(batch_code="LOT-202611-01").first()
    assert saved_batch is not None
    assert isinstance(saved_batch.initial_quantity, Decimal)
    assert saved_batch.initial_quantity == Decimal("20.000")
    assert saved_batch.unit_cost_ex_vat == Decimal("285.5000")

    saved_tx = session.query(SalesTransaction).filter_by(receipt_no="FIS-2026-0001").first()
    assert saved_tx is not None
    assert isinstance(saved_tx.net_amount_ex_vat, Decimal)
    assert saved_tx.net_amount_ex_vat == Decimal("445.54")

    saved_alloc = session.query(SalesItemBatchAllocation).first()
    assert saved_alloc.allocated_quantity == Decimal("1.000")
    assert saved_alloc.total_cost == Decimal("285.50")
