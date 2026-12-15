"""
SabahBrifingiAI — FEFO, Stok Maliyeti ve Değişmez Stok Defteri Bütünlük Testleri (Öncelik 2)
Tüm testler izole SQLite :memory: veritabanında sentetik verilerle çalışır.
"""

import io
import pytest
from decimal import Decimal
from datetime import date, datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.models.base import Base, get_db
from backend.app.models.retail import (
    RetailTenant, Branch, RetailUser, VatRate, ProductCategory, Product,
    ProductBatch, SalesTransaction, SalesItem, SalesItemBatchAllocation,
    InventoryMovement
)
from backend.app.core.auth import create_access_token, hash_password
from backend.app.core.types import UnitConverter, InvalidUnitQuantityError
from backend.app.analytics.retail_kpi_engine import (
    allocate_sales_item_fefo,
    reverse_sales_item_allocation,
    record_stock_count_variance,
    calculate_branch_daily_kpis
)
from backend.app.adapters.retail_excel_adapter import RetailExcelAdapter


@pytest.fixture
def fefo_env():
    """Her test için tertemiz izole :memory: SQLite ortamı oluşturur."""
    eng = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )
    Base.metadata.create_all(bind=eng)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    db = Session()

    tenant = RetailTenant(id="T-FEFO", code="FEFO_TEST", name="FEFO Test Şarküteri")
    db.add(tenant)
    db.flush()

    branch = Branch(id="BR-FEFO-1", tenant_id=tenant.id, code="F01", name="Kadıköy Test", is_active=True)
    db.add(branch)
    db.flush()

    vat = VatRate(name="Gıda %10", rate=Decimal("0.1000"))
    db.add(vat)
    db.flush()

    cat = ProductCategory(id="CAT-FEFO", tenant_id=tenant.id, code="PEY", name="Peynir")
    db.add(cat)
    db.flush()

    prod_kg = Product(
        id="PRD-KG", tenant_id=tenant.id, category_id=cat.id, vat_rate_id=vat.id,
        barcode="8699000001", sku_code="PEY-KG", name="Ezine Peyniri", unit="KG"
    )
    prod_adet = Product(
        id="PRD-ADET", tenant_id=tenant.id, category_id=cat.id, vat_rate_id=vat.id,
        barcode="8699000002", sku_code="SUC-ADET", name="Kangal Sucuk", unit="ADET"
    )
    db.add_all([prod_kg, prod_adet])
    db.flush()

    admin = RetailUser(
        id="USR-FEFO-ADMIN", tenant_id=tenant.id, branch_id=None,
        username="fefo_admin", full_name="FEFO Admin",
        hashed_password=hash_password("Fefo123!"), role="ADMIN", is_active=True
    )
    db.add(admin)
    db.commit()

    yield db, tenant, branch, prod_kg, prod_adet, admin, Session

    db.close()
    eng.dispose()


def _add_tx_and_item(db, tenant_id, branch_id, product_id, qty, unit="KG", receipt_no="R-001"):
    tx = SalesTransaction(
        tenant_id=tenant_id,
        branch_id=branch_id,
        receipt_no=receipt_no,
        transaction_uuid=f"tx-{receipt_no}",
        transaction_time=datetime(2026, 11, 15, 10, 0, 0),
        gross_amount=Decimal("1000.00"),
        discount_amount=Decimal("0.00"),
        net_amount_ex_vat=Decimal("909.09"),
        vat_amount=Decimal("90.91"),
        total_cost_amount=Decimal("0.00"),
        status="COMPLETED",
        data_source="ERP_IMPORT"
    )
    db.add(tx)
    db.flush()
    item = SalesItem(
        transaction_id=tx.id,
        product_id=product_id,
        quantity=qty,
        unit=unit,
        unit_price_inc_vat=Decimal("200.00"),
        discount_amount=Decimal("0.00"),
        net_amount_ex_vat=Decimal("909.09"),
        vat_rate=Decimal("0.1000"),
        total_cost_amount=Decimal("0.00")
    )
    db.add(item)
    db.flush()
    return tx, item


def test_01_sufficient_stock_fefo_ordering_and_cost(fefo_env):
    """Yeterli stokta en yakın SKT'li partiden başlanarak doğru FEFO tahsisi ve maliyeti."""
    db, tenant, branch, prod_kg, _, _, _ = fefo_env
    sales_day = date(2026, 11, 15)

    lot_late = ProductBatch(
        id="LOT-LATE", tenant_id=tenant.id, branch_id=branch.id, product_id=prod_kg.id,
        batch_code="L-LATE", expiration_date=sales_day + timedelta(days=30),
        initial_quantity=Decimal("10.000"), current_quantity=Decimal("10.000"),
        unit_cost_ex_vat=Decimal("250.0000"), is_active=True
    )
    lot_early = ProductBatch(
        id="LOT-EARLY", tenant_id=tenant.id, branch_id=branch.id, product_id=prod_kg.id,
        batch_code="L-EARLY", expiration_date=sales_day + timedelta(days=5),
        initial_quantity=Decimal("4.000"), current_quantity=Decimal("4.000"),
        unit_cost_ex_vat=Decimal("180.0000"), is_active=True
    )
    db.add_all([lot_late, lot_early])
    db.flush()

    _, item = _add_tx_and_item(db, tenant.id, branch.id, prod_kg.id, Decimal("6.000"))

    allocs, total_cost, unalloc = allocate_sales_item_fefo(
        db, branch.id, prod_kg.id, Decimal("6.000"), item.id,
        sales_date=sales_day, tenant_id=tenant.id
    )
    assert unalloc == Decimal("0.000")
    assert len(allocs) == 2
    assert allocs[0].batch_id == "LOT-EARLY"
    assert allocs[0].allocated_quantity == Decimal("4.000")
    assert allocs[1].batch_id == "LOT-LATE"
    assert allocs[1].allocated_quantity == Decimal("2.000")
    # 4 * 180 + 2 * 250 = 720 + 500 = 1220.00
    assert total_cost == Decimal("1220.00")
    assert lot_early.current_quantity == Decimal("0.000")
    assert lot_early.is_active is False
    assert lot_late.current_quantity == Decimal("8.000")


def test_02_insufficient_stock_marks_reconciliation_req_in_api_and_excel(fefo_env, tmp_path):
    """Yetersiz stokta eksik tahsis (unalloc > 0) hem ERP sync hem Excel aktarımında RECONCILIATION_REQ olur."""
    db, tenant, branch, prod_kg, _, admin, Session = fefo_env
    sales_day = date(2026, 11, 15)

    # Sadece 2 KG stok var
    db.add(ProductBatch(
        id="LOT-SMALL", tenant_id=tenant.id, branch_id=branch.id, product_id=prod_kg.id,
        batch_code="L-SM", expiration_date=sales_day + timedelta(days=10),
        initial_quantity=Decimal("2.000"), current_quantity=Decimal("2.000"),
        unit_cost_ex_vat=Decimal("150.0000"), is_active=True
    ))
    db.commit()

    def _override_db():
        s = Session()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_db
    tc = TestClient(app)
    token = create_access_token(admin.id, tenant.id, admin.username, admin.role)

    try:
        # A. ERP Sync üzerinden 5 KG satış (2 KG stok mevcut -> 3 KG unalloc)
        resp = tc.post(
            "/api/retail/sync/events",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "branch_id": branch.id,
                "events": [{
                    "event_uuid": "ev-unalloc-1",
                    "branch_id": branch.id,
                    "sequence_no": 1,
                    "event_type": "ERP_SALES_IMPORT",
                    "payload": {
                        "receipt_no": "R-UNALLOC-1",
                        "transaction_time": "2026-11-15T11:00:00",
                        "gross_amount": "1500.00",
                        "net_amount_ex_vat": "1363.64",
                        "vat_amount": "136.36",
                        "items": [{
                            "product_id": prod_kg.id,
                            "quantity": "5.000",
                            "unit": "KG",
                            "unit_price_inc_vat": "300.00",
                            "net_amount_ex_vat": "1363.64"
                        }]
                    }
                }]
            }
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["results"][0]["status"] == "RECONCILIATION_REQ"
        assert body["results"][0]["cost_complete"] is False
        assert Decimal(body["results"][0]["unallocated_qty"]) == Decimal("3.000")

        check_s = Session()
        tx = check_s.query(SalesTransaction).filter(SalesTransaction.receipt_no == "R-UNALLOC-1").first()
        assert tx is not None
        assert tx.status == "RECONCILIATION_REQ"
        assert "EKSIK_FEFO_TAHSIS" in (tx.notes or "")

        # KPI motoru RECONCILIATION_REQ işlemi tamamlanmış satışlara katmamalı, ayrı sayaçta bildirmeli
        kpi = calculate_branch_daily_kpis(check_s, branch.id, sales_day, tenant_id=tenant.id)
        assert kpi["transaction_count"] == 0
        assert kpi["reconciliation_required_count"] == 1
        check_s.close()

        # B. Excel aktarımında stok bittiği için (0 KG) 2 KG satış -> RECONCILIATION_REQ
        csv_file = tmp_path / "sales_short.csv"
        csv_file.write_text(
            "Fiş No;Tarih;Barkod;Ürün Adı;Miktar;Birim;Birim Fiyat\n"
            "EX-SHORT-1;2026-11-15;8699000001;Ezine Peyniri;2;KG;300\n",
            encoding="utf-8"
        )
        parsed = RetailExcelAdapter.parse_and_validate(csv_file)
        s2 = Session()
        commit_res = RetailExcelAdapter.commit_to_database(s2, parsed, tenant.id, branch.id, imported_by=admin.id)
        assert commit_res["reconciliation_required_count"] == 1
        assert commit_res["total_unallocated_qty"] == Decimal("2.000")
        tx_ex = s2.query(SalesTransaction).filter(SalesTransaction.receipt_no == "EX-SHORT-1").first()
        assert tx_ex.status == "RECONCILIATION_REQ"
        s2.close()
    finally:
        app.dependency_overrides.clear()


def test_03_expired_lot_strictly_excluded(fefo_env):
    """SKT'si geçmiş lot stokta kalsa dahi kesinlikle tahsise alınmamalıdır."""
    db, tenant, branch, prod_kg, _, _, _ = fefo_env
    sales_day = date(2026, 11, 15)

    lot_expired = ProductBatch(
        id="LOT-EXP", tenant_id=tenant.id, branch_id=branch.id, product_id=prod_kg.id,
        batch_code="L-EXP", expiration_date=sales_day - timedelta(days=1),
        initial_quantity=Decimal("50.000"), current_quantity=Decimal("50.000"),
        unit_cost_ex_vat=Decimal("100.0000"), is_active=True
    )
    db.add(lot_expired)
    db.flush()

    _, item = _add_tx_and_item(db, tenant.id, branch.id, prod_kg.id, Decimal("3.000"))
    allocs, cost, unalloc = allocate_sales_item_fefo(
        db, branch.id, prod_kg.id, Decimal("3.000"), item.id,
        sales_date=sales_day, tenant_id=tenant.id
    )
    assert len(allocs) == 0
    assert cost == Decimal("0.00")
    assert unalloc == Decimal("3.000")
    assert lot_expired.current_quantity == Decimal("50.000")


def test_04_duplicate_allocation_and_competing_transactions_prevented(fefo_env):
    """Aynı kalem için mükerrer tahsis ve iki farklı işlemde aynı lotun mükerrer tüketimi engellenmeli."""
    db, tenant, branch, prod_kg, _, _, _ = fefo_env
    sales_day = date(2026, 11, 15)

    lot = ProductBatch(
        id="LOT-SINGLE", tenant_id=tenant.id, branch_id=branch.id, product_id=prod_kg.id,
        batch_code="L-S1", expiration_date=sales_day + timedelta(days=15),
        initial_quantity=Decimal("5.000"), current_quantity=Decimal("5.000"),
        unit_cost_ex_vat=Decimal("200.0000"), is_active=True
    )
    db.add(lot)
    db.flush()

    _, item1 = _add_tx_and_item(db, tenant.id, branch.id, prod_kg.id, Decimal("4.000"), receipt_no="R-DUP-1")

    # İlk tahsis: 4 KG düşülür (kalan 1 KG)
    a1, c1, u1 = allocate_sales_item_fefo(
        db, branch.id, prod_kg.id, Decimal("4.000"), item1.id, sales_date=sales_day, tenant_id=tenant.id
    )
    assert u1 == Decimal("0.000")
    assert lot.current_quantity == Decimal("1.000")

    # Aynı sales_item_id için ikinci çağrı: stok tekrar düşülmemeli!
    a1_again, c1_again, u1_again = allocate_sales_item_fefo(
        db, branch.id, prod_kg.id, Decimal("4.000"), item1.id, sales_date=sales_day, tenant_id=tenant.id
    )
    assert len(a1_again) == len(a1)
    assert c1_again == c1
    assert u1_again == Decimal("0.000")
    assert lot.current_quantity == Decimal("1.000")  # Değişmedi!

    # İkinci farklı işlem aynı lottan 4 KG isterse yalnızca kalan 1 KG tahsis edilmeli, 3 KG unalloc dönmeli
    _, item2 = _add_tx_and_item(db, tenant.id, branch.id, prod_kg.id, Decimal("4.000"), receipt_no="R-DUP-2")
    a2, c2, u2 = allocate_sales_item_fefo(
        db, branch.id, prod_kg.id, Decimal("4.000"), item2.id, sales_date=sales_day, tenant_id=tenant.id
    )
    assert a2[0].allocated_quantity == Decimal("1.000")
    assert c2 == Decimal("200.00")
    assert u2 == Decimal("3.000")
    assert lot.current_quantity == Decimal("0.000")  # Asla negatif olmaz!


def test_05_cancellation_and_return_immutable_reversal(fefo_env):
    """İptal/iade işleminde geçmiş hareketler silinmeden ters stok hareketi (RETURN_REVERSAL) oluşturulmalı."""
    db, tenant, branch, prod_kg, _, _, _ = fefo_env
    sales_day = date(2026, 11, 15)

    lot = ProductBatch(
        id="LOT-REV", tenant_id=tenant.id, branch_id=branch.id, product_id=prod_kg.id,
        batch_code="L-REV", expiration_date=sales_day + timedelta(days=20),
        initial_quantity=Decimal("10.000"), current_quantity=Decimal("10.000"),
        unit_cost_ex_vat=Decimal("120.0000"), is_active=True
    )
    db.add(lot)
    db.flush()

    _, item = _add_tx_and_item(db, tenant.id, branch.id, prod_kg.id, Decimal("10.000"), receipt_no="R-REV-1")
    allocate_sales_item_fefo(db, branch.id, prod_kg.id, Decimal("10.000"), item.id, sales_date=sales_day, tenant_id=tenant.id)
    assert lot.current_quantity == Decimal("0.000")
    assert lot.is_active is False

    # Ters kayıt oluştur
    rev1 = reverse_sales_item_allocation(db, item.id, reason="Müşteri iadesi", created_by="admin")
    assert rev1["status"] == "REVERSED"
    assert rev1["reversed_quantity"] == Decimal("10.000")
    assert rev1["reversed_cost"] == Decimal("1200.00")
    assert lot.current_quantity == Decimal("10.000")
    assert lot.is_active is True

    # Eski SALE hareketi silinmemiş, yeni RETURN_REVERSAL hareketi eklenmiş olmalı (immutable ledger)
    mvs = db.query(InventoryMovement).filter(InventoryMovement.batch_id == lot.id).all()
    assert {m.movement_type for m in mvs} == {"SALE", "RETURN_REVERSAL"}

    # İkinci kez ters kayıt çağrılırsa idempotent engellenmeli (stok 20'ye çıkmamalı)
    rev2 = reverse_sales_item_allocation(db, item.id, reason="Tekrar çağrı")
    assert rev2["status"] == "ALREADY_REVERSED"
    assert lot.current_quantity == Decimal("10.000")


def test_06_unit_conversions_and_base_unit_in_ledger(fefo_env):
    """KG/GR/ADET/PAKET/KOLİ dönüşümleri ve stok defterinde ürünün gerçek taban biriminin yazılması."""
    db, tenant, branch, prod_kg, prod_adet, _, _ = fefo_env
    sales_day = date(2026, 11, 15)

    # 1. Merkezi dönüşüm kuralları
    assert UnitConverter.validate_and_normalize(Decimal("500"), "GR") == (Decimal("0.5"), "KG")
    assert UnitConverter.validate_and_normalize(Decimal("2"), "PAKET", pack_multiplier=Decimal("0.250"), pack_base_unit="KG") == (Decimal("0.500"), "KG")
    assert UnitConverter.validate_and_normalize(Decimal("3"), "KOLI", pack_multiplier=Decimal("12"), pack_base_unit="ADET") == (Decimal("36"), "ADET")
    with pytest.raises(InvalidUnitQuantityError):
        UnitConverter.validate_and_normalize(Decimal("1.5"), "ADET")

    # 2. GR satışının KG partiden düşülmesi
    lot_kg = ProductBatch(
        id="LOT-GR", tenant_id=tenant.id, branch_id=branch.id, product_id=prod_kg.id,
        batch_code="L-GR", expiration_date=sales_day + timedelta(days=10),
        initial_quantity=Decimal("2.000"), current_quantity=Decimal("2.000"),
        unit_cost_ex_vat=Decimal("400.0000"), is_active=True
    )
    lot_adet = ProductBatch(
        id="LOT-ADET", tenant_id=tenant.id, branch_id=branch.id, product_id=prod_adet.id,
        batch_code="L-ADET", expiration_date=sales_day + timedelta(days=10),
        initial_quantity=Decimal("20.000"), current_quantity=Decimal("20.000"),
        unit_cost_ex_vat=Decimal("85.0000"), is_active=True
    )
    db.add_all([lot_kg, lot_adet])
    db.flush()

    _, item_gr = _add_tx_and_item(db, tenant.id, branch.id, prod_kg.id, Decimal("750"), unit="GR", receipt_no="R-GR-1")
    _, cost_gr, unalloc_gr = allocate_sales_item_fefo(
        db, branch.id, prod_kg.id, Decimal("750"), item_gr.id,
        sales_date=sales_day, tenant_id=tenant.id, unit="GR"
    )
    assert unalloc_gr == Decimal("0.000")
    assert lot_kg.current_quantity == Decimal("1.250")  # 2.000 - 0.750
    assert cost_gr == Decimal("300.00")  # 0.750 * 400

    # 3. ADET ürününde defter base_unit="ADET" olmalı (sabit "KG" hatası olmamalı)
    _, item_ad = _add_tx_and_item(db, tenant.id, branch.id, prod_adet.id, Decimal("3"), unit="ADET", receipt_no="R-AD-1")
    _, cost_ad, unalloc_ad = allocate_sales_item_fefo(
        db, branch.id, prod_adet.id, Decimal("3"), item_ad.id,
        sales_date=sales_day, tenant_id=tenant.id, unit="ADET"
    )
    assert unalloc_ad == Decimal("0.000")
    assert cost_ad == Decimal("255.00")
    mv_ad = db.query(InventoryMovement).filter(InventoryMovement.source_id == item_ad.id).first()
    assert mv_ad.base_unit == "ADET"


def test_07_decimal_precision_and_rounding(fefo_env):
    """Ondalıklı miktar ve parasal hesaplamalarda float kayması olmadan kuruş hassasiyeti."""
    db, tenant, branch, prod_kg, _, _, _ = fefo_env
    sales_day = date(2026, 11, 15)

    lot = ProductBatch(
        id="LOT-DEC", tenant_id=tenant.id, branch_id=branch.id, product_id=prod_kg.id,
        batch_code="L-DEC", expiration_date=sales_day + timedelta(days=10),
        initial_quantity=Decimal("1.000"), current_quantity=Decimal("1.000"),
        unit_cost_ex_vat=Decimal("199.9900"), is_active=True
    )
    db.add(lot)
    db.flush()

    _, item = _add_tx_and_item(db, tenant.id, branch.id, prod_kg.id, Decimal("0.335"), receipt_no="R-DEC-1")
    _, cost, unalloc = allocate_sales_item_fefo(
        db, branch.id, prod_kg.id, Decimal("0.335"), item.id, sales_date=sales_day, tenant_id=tenant.id
    )
    assert unalloc == Decimal("0.000")
    # 0.335 * 199.99 = 66.99665 -> ROUND_HALF_UP => 67.00
    assert isinstance(cost, Decimal)
    assert cost == Decimal("67.00")
    assert lot.current_quantity == Decimal("0.665")


def test_08_stock_count_variance_immutable_adjustment(fefo_env):
    """Stok sayım farkı (eksik ve fazla) geçmiş hareketi silmeden COUNT_ADJUSTMENT oluşturur."""
    db, tenant, branch, prod_kg, _, _, _ = fefo_env
    sales_day = date(2026, 11, 15)

    lot = ProductBatch(
        id="LOT-CNT", tenant_id=tenant.id, branch_id=branch.id, product_id=prod_kg.id,
        batch_code="L-CNT", expiration_date=sales_day + timedelta(days=10),
        initial_quantity=Decimal("10.000"), current_quantity=Decimal("10.000"),
        unit_cost_ex_vat=Decimal("100.0000"), is_active=True
    )
    db.add(lot)
    db.flush()

    # Fiziksel sayımda 8.500 KG çıktı (-1.500 KG açık)
    res_neg = record_stock_count_variance(
        db, tenant.id, branch.id, lot.id, Decimal("8.500"), count_reference="SAYIM-01"
    )
    assert res_neg["status"] == "ADJUSTED"
    assert res_neg["variance_quantity"] == Decimal("-1.500")
    assert res_neg["variance_cost"] == Decimal("150.00")
    assert lot.current_quantity == Decimal("8.500")

    # Sonraki sayımda 9.000 KG çıktı (+0.500 KG fazla)
    res_pos = record_stock_count_variance(
        db, tenant.id, branch.id, lot.id, Decimal("9.000"), count_reference="SAYIM-02"
    )
    assert res_pos["variance_quantity"] == Decimal("0.500")
    assert lot.current_quantity == Decimal("9.000")

    mvs = db.query(InventoryMovement).filter(
        InventoryMovement.batch_id == lot.id,
        InventoryMovement.movement_type == "COUNT_ADJUSTMENT"
    ).all()
    assert len(mvs) == 2
