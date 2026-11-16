"""
SabahBrifingiAI Retail Edition — Paket 2 Analitik, FEFO ve Stok Doğrulama Testleri
Çok partili FEFO tahsisini, atomik kesim firesi maliyet dağıtımını,
çift kârlılık standartlarını ve stok defteri mutabakatını doğrular.
"""

import pytest
from decimal import Decimal
from datetime import date, datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.models.base import Base
from backend.app.models.retail import (
    RetailTenant, Branch, VatRate, ProductCategory, Product,
    ProductBatch, InventoryMovement, SalesTransaction, SalesItem,
    SalesItemBatchAllocation, SpoilageRecord
)
from backend.app.analytics.retail_kpi_engine import (
    allocate_sales_item_fefo,
    calculate_sales_gross_profit,
    calculate_operational_gross_profit,
    calculate_direct_spoilage_rate,
    calculate_branch_daily_kpis
)
from backend.app.analytics.atomic_prep_service import (
    execute_cutting_prep, CuttingPrepError
)
from backend.app.analytics.ledger_verifier import verify_branch_inventory_ledger


@pytest.fixture(scope="function")
def retail_session():
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


def setup_base_master_data(session):
    tenant = RetailTenant(code="TENANT_1", name="Gourmet Şarküteri")
    session.add(tenant)
    session.flush()

    branch = Branch(tenant_id=tenant.id, code="KADIKOY", name="Kadıköy Şubesi")
    session.add(branch)

    vat = VatRate(name="Gıda KDV", rate=Decimal("0.0100"))
    session.add(vat)

    cat = ProductCategory(tenant_id=tenant.id, code="PEYNIR", name="Peynirler")
    session.add(cat)
    session.flush()

    product = Product(
        tenant_id=tenant.id,
        category_id=cat.id,
        vat_rate_id=vat.id,
        barcode="8690001001",
        sku_code="P-KASAR-01",
        name="Trakya Eski Kaşar (kg)",
        unit="KG",
        is_weighted=True
    )
    session.add(product)
    session.flush()
    return tenant, branch, product


def test_fefo_multi_batch_allocation(retail_session):
    """
    Bir satış satırının birden fazla partiden FEFO (İlk SKT İlk Çıkar) ile karşılanması.
    Parti 1: SKT 2026-11-10, 3 kg @ 200 TL
    Parti 2: SKT 2026-11-20, 5 kg @ 250 TL
    Talep: 4.5 kg -> 3 kg Parti 1'den (tükenir), 1.5 kg Parti 2'den (3.5 kg kalır).
    """
    session = retail_session
    tenant, branch, product = setup_base_master_data(session)

    today = date.today()
    b1 = ProductBatch(
        tenant_id=tenant.id,
        branch_id=branch.id,
        product_id=product.id,
        batch_code="B1-ESKI",
        expiration_date=today + timedelta(days=10),
        initial_quantity=Decimal("3.000"),
        current_quantity=Decimal("3.000"),
        unit_cost_ex_vat=Decimal("200.0000"),
        is_active=True
    )
    b2 = ProductBatch(
        tenant_id=tenant.id,
        branch_id=branch.id,
        product_id=product.id,
        batch_code="B2-YENI",
        expiration_date=today + timedelta(days=20),
        initial_quantity=Decimal("5.000"),
        current_quantity=Decimal("5.000"),
        unit_cost_ex_vat=Decimal("250.0000"),
        is_active=True
    )
    session.add_all([b1, b2])
    session.flush()

    # Satış kalemi oluştur
    allocations, total_cost, unallocated = allocate_sales_item_fefo(
        db=session,
        branch_id=branch.id,
        product_id=product.id,
        required_qty=Decimal("4.500"),
        sales_item_id="item-test-uuid-1",
        event_uuid="event-test-uuid-1"
    )
    session.flush()

    assert unallocated == Decimal("0.000")
    assert len(allocations) == 2

    # Tahsis 1: b1'den 3 kg
    assert allocations[0].batch_id == b1.id
    assert allocations[0].allocated_quantity == Decimal("3.000")
    assert allocations[0].total_cost == Decimal("600.00") # 3 * 200

    # Tahsis 2: b2'den 1.5 kg
    assert allocations[1].batch_id == b2.id
    assert allocations[1].allocated_quantity == Decimal("1.500")
    assert allocations[1].total_cost == Decimal("375.00") # 1.5 * 250

    # Toplam Maliyet: 600 + 375 = 975 TL
    assert total_cost == Decimal("975.00")

    # Parti stok durumları
    assert b1.current_quantity == Decimal("0.000")
    assert b1.is_active is False
    assert b2.current_quantity == Decimal("3.500")
    assert b2.is_active is True

    # Stok Defteri (InventoryMovements)
    movements = session.query(InventoryMovement).filter_by(source_id="item-test-uuid-1").all()
    assert len(movements) == 2
    assert movements[0].movement_type == "SALE"


def test_atomic_cutting_prep_effective_cost(retail_session):
    """
    10 kg Blok Kaşar @ 300 TL/kg (Toplam: 3.000 TL)
    Kesim sonucu: 9 kg dilimlenmiş ürün, 1 kg hazırlık firesi.
    Yeni Birim Maliyet = 3.000 / 9 = 333.3333 TL/kg olmalı.
    """
    session = retail_session
    tenant, branch, parent_product = setup_base_master_data(session)

    # Çocuk ürün (Dilimli Kaşar)
    child_product = Product(
        tenant_id=tenant.id,
        category_id=parent_product.category_id,
        vat_rate_id=parent_product.vat_rate_id,
        barcode="8690001002",
        sku_code="P-DILIM-01",
        name="Trakya Dilimli Kaşar (kg)",
        unit="KG",
        is_weighted=True
    )
    session.add(child_product)
    session.flush()

    # Ana parti: 10 kg @ 300 TL
    parent_batch = ProductBatch(
        tenant_id=tenant.id,
        branch_id=branch.id,
        product_id=parent_product.id,
        batch_code="LOT-BLOK-10KG",
        expiration_date=date(2026, 12, 31),
        initial_quantity=Decimal("10.000"),
        current_quantity=Decimal("10.000"),
        unit_cost_ex_vat=Decimal("300.0000"),
        is_active=True
    )
    session.add(parent_batch)
    session.flush()

    # Atomik kesim işlemini çalıştır
    child_batch, prep_log = execute_cutting_prep(
        db=session,
        tenant_id=tenant.id,
        branch_id=branch.id,
        parent_batch_id=parent_batch.id,
        child_product_id=child_product.id,
        child_batch_code="LOT-DILIM-9KG",
        parent_consumed_qty=Decimal("10.000"),
        net_produced_qty=Decimal("9.000"),
        expiration_date=date(2026, 12, 20),
        operator_user_id="user-mehmet-usta"
    )
    session.flush()

    # Doğrulamalar
    assert parent_batch.current_quantity == Decimal("0.000")
    assert parent_batch.is_active is False

    assert child_batch.current_quantity == Decimal("9.000")
    # 3000 / 9 = 333.3333 TL/kg
    assert child_batch.unit_cost_ex_vat == Decimal("333.3333")

    assert prep_log.prep_loss_qty == Decimal("1.000")
    assert prep_log.new_effective_unit_cost == Decimal("333.3333")

    # Hareket defterinde PREP_CONSUMPTION ve PREP_OUTPUT oluşmalı
    consume_mv = session.query(InventoryMovement).filter_by(movement_type="PREP_CONSUMPTION").first()
    assert consume_mv.quantity_out == Decimal("10.000")

    output_mv = session.query(InventoryMovement).filter_by(movement_type="PREP_OUTPUT").first()
    assert output_mv.quantity_in == Decimal("9.000")


def test_cutting_prep_error_handling(retail_session):
    """Mevcut stoktan fazla tüketim talep edilirse CuttingPrepError fırlatılmalı."""
    session = retail_session
    tenant, branch, parent_product = setup_base_master_data(session)

    batch = ProductBatch(
        tenant_id=tenant.id,
        branch_id=branch.id,
        product_id=parent_product.id,
        batch_code="LOT-AZ",
        expiration_date=date(2026, 12, 31),
        initial_quantity=Decimal("5.000"),
        current_quantity=Decimal("5.000"),
        unit_cost_ex_vat=Decimal("200.0000"),
        is_active=True
    )
    session.add(batch)
    session.flush()

    with pytest.raises(CuttingPrepError):
        execute_cutting_prep(
            db=session,
            tenant_id=tenant.id,
            branch_id=branch.id,
            parent_batch_id=batch.id,
            child_product_id="child-1",
            child_batch_code="child-b1",
            parent_consumed_qty=Decimal("8.000"), # 5 kg varken 8 kg tüketmeye çalışıyor
            net_produced_qty=Decimal("7.000"),
            expiration_date=date(2026, 12, 1)
        )


def test_two_profitability_metrics_and_spoilage(retail_session):
    """
    İki kârlılık göstergesinin matematiksel doğruluğu:
    Net Satış: 100.000 TL
    SMM: 70.000 TL
    -> 1. Satış Brüt Kârı = 30.000 TL (%30.00)
    Doğrudan Fire: 5.000 TL
    -> 2. Operasyonel Brüt Kâr = 25.000 TL (%25.00)
    Doğrudan Fire Oranı = %5.00
    """
    net_sales = Decimal("100000.00")
    cogs = Decimal("70000.00")
    direct_spoilage = Decimal("5000.00")

    sales_profit, sales_margin = calculate_sales_gross_profit(net_sales, cogs)
    assert sales_profit == Decimal("30000.00")
    assert sales_margin == Decimal("30.00")

    op_profit, op_margin = calculate_operational_gross_profit(sales_profit, direct_spoilage, net_sales)
    assert op_profit == Decimal("25000.00")
    assert op_margin == Decimal("25.00")

    spoilage_rate = calculate_direct_spoilage_rate(direct_spoilage, net_sales)
    assert spoilage_rate == Decimal("5.00")


def test_ledger_verifier_consistency(retail_session):
    """
    Mal kabul ve satış sonrası defter doğrulayıcının (Ledger Verifier)
    PERFECT_MATCH sonucunu vermesi.
    """
    session = retail_session
    tenant, branch, product = setup_base_master_data(session)

    # 10 kg Mal Kabul yapılmış bir parti
    batch = ProductBatch(
        tenant_id=tenant.id,
        branch_id=branch.id,
        product_id=product.id,
        batch_code="LOT-100",
        expiration_date=date(2026, 12, 31),
        initial_quantity=Decimal("10.000"),
        current_quantity=Decimal("10.000"),
        unit_cost_ex_vat=Decimal("200.0000")
    )
    session.add(batch)

    # Deftere Giriş Hareketi (10 kg)
    mv_in = InventoryMovement(
        tenant_id=tenant.id,
        branch_id=branch.id,
        product_id=product.id,
        batch_id=batch.id,
        movement_type="GOODS_RECEIPT",
        quantity_in=Decimal("10.000"),
        quantity_out=Decimal("0.000"),
        base_unit="KG",
        unit_cost=Decimal("200.0000"),
        total_cost=Decimal("2000.00"),
        source_type="PURCHASE_RECEIPT",
        source_id="receipt-1"
    )
    session.add(mv_in)
    session.flush()

    # 2 kg Satış yapıldı
    batch.current_quantity -= Decimal("2.000") # Kalan: 8 kg
    mv_out = InventoryMovement(
        tenant_id=tenant.id,
        branch_id=branch.id,
        product_id=product.id,
        batch_id=batch.id,
        movement_type="SALE",
        quantity_in=Decimal("0.000"),
        quantity_out=Decimal("2.000"),
        base_unit="KG",
        unit_cost=Decimal("200.0000"),
        total_cost=Decimal("400.00"),
        source_type="SALES_ITEM",
        source_id="sale-item-1"
    )
    session.add(mv_out)
    session.flush()

    # Doğrulayıcıyı çalıştır
    result = verify_branch_inventory_ledger(session, branch.id)
    assert result["is_consistent"] is True
    assert result["status"] == "PERFECT_MATCH"
    assert result["discrepancies_count"] == 0

