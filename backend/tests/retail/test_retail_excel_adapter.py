"""
SabahBrifingiAI Retail Edition — Paket 3 Perakende Excel/CSV Adaptör Testleri
Sütun eşleme, SHA-256 mükerrerlik engeli, formül enjeksiyonu temizliği ve DB aktarımını test eder.
"""

import pytest
from pathlib import Path
from decimal import Decimal
from datetime import date
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.models.base import Base
from backend.app.models.retail import (
    RetailTenant, Branch, VatRate, ProductCategory, Product, ProductBatch,
    SalesTransaction, SalesItem, SalesItemBatchAllocation
)
from backend.app.adapters.retail_excel_adapter import RetailExcelAdapter

SAMPLE_DIR = Path(__file__).resolve().parent.parent.parent.parent / "data" / "sample" / "retail"


@pytest.fixture(scope="function")
def adapter_session():
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


def test_parse_sample_excel_file():
    excel_file = SAMPLE_DIR / "gunluk_satislar_kadikoy.xlsx"
    assert excel_file.exists()

    result = RetailExcelAdapter.parse_and_validate(excel_file)
    assert result["valid_rows_count"] > 0
    assert result["error_rows_count"] == 0
    assert result["receipts_count"] > 0
    assert result["total_net_turnover"] > Decimal("0.00")
    assert "receipt_no" in result["matched_columns"]
    assert len(result["file_hash"]) == 64


def test_parse_sample_csv_file():
    csv_file = SAMPLE_DIR / "gunluk_satislar_besiktas.csv"
    assert csv_file.exists()

    result = RetailExcelAdapter.parse_and_validate(csv_file)
    assert result["valid_rows_count"] > 0
    assert result["error_rows_count"] == 0
    assert result["receipts_count"] > 0


def test_commit_parsed_excel_to_db(adapter_session):
    session = adapter_session

    # Temel Master Data
    tenant = RetailTenant(code="TENANT_EXCEL", name="Gourmet Şarküteri")
    session.add(tenant)
    session.flush()

    branch = Branch(tenant_id=tenant.id, code="KADIKOY", name="Kadıköy Şubesi")
    session.add(branch)

    vat = VatRate(name="Gıda KDV", rate=Decimal("0.0100"))
    session.add(vat)

    cat = ProductCategory(tenant_id=tenant.id, code="PEYNIR", name="Peynirler")
    session.add(cat)
    session.flush()

    # Bir ürün ve FEFO partisi oluştur
    prod = Product(
        tenant_id=tenant.id,
        category_id=cat.id,
        vat_rate_id=vat.id,
        barcode="869001001",
        sku_code="P-KASAR-01",
        name="Trakya Eski Kaşar",
        unit="KG",
        is_weighted=True
    )
    session.add(prod)
    session.flush()

    batch = ProductBatch(
        tenant_id=tenant.id,
        branch_id=branch.id,
        product_id=prod.id,
        batch_code="BATCH-INITIAL",
        expiration_date=date(2026, 12, 31),
        initial_quantity=Decimal("100.000"),
        current_quantity=Decimal("100.000"),
        unit_cost_ex_vat=Decimal("200.0000"),
        is_active=True
    )
    session.add(batch)
    session.commit()

    # Excel dosyasını oku ve aktar
    excel_file = SAMPLE_DIR / "gunluk_satislar_kadikoy.xlsx"
    parsed = RetailExcelAdapter.parse_and_validate(excel_file)
    
    commit_res = RetailExcelAdapter.commit_to_database(
        db=session,
        parsed_preview=parsed,
        tenant_id=tenant.id,
        branch_id=branch.id,
        imported_by="test-user"
    )

    assert commit_res["committed_receipts_count"] > 0
    
    # DB'de fişlerin oluştuğunu doğrula
    db_tx_count = session.query(SalesTransaction).count()
    assert db_tx_count == commit_res["committed_receipts_count"]

    # Aynı dosya tekrar aktarıldığında mükerrer fiş eklenmemeli
    commit_res_2 = RetailExcelAdapter.commit_to_database(
        db=session,
        parsed_preview=parsed,
        tenant_id=tenant.id,
        branch_id=branch.id,
        imported_by="test-user"
    )
    assert commit_res_2["committed_receipts_count"] == 0
    assert session.query(SalesTransaction).count() == db_tx_count


def test_detect_retail_file_subtypes_and_clean_db_reconciliation_flow(adapter_session, tmp_path):
    """
    Temiz boş DB senaryosu:
    1) Sadece satış dosyası yüklendiğinde ürün kartları otomatik oluşur, belgeler RECONCILIATION_REQ
       kalır (sahte kâr üretilmez), ancak briefing/KPI motoru reconciliation_gross_turnover tutarını raporlar.
    2) Sonradan Mal Kabul / Stok dosyası yüklendiğinde bekleyen satışlar otomatik FEFO ile
       COMPLETED durumuna yükseltilir ve gerçek SMM + kâr hesaplanır.
    3) Fire dosyası yüklendiğinde SpoilageRecord oluşur.
    """
    from backend.app.models.retail import SpoilageRecord
    from backend.app.reporting.retail_briefing_generator import generate_retail_morning_briefing

    # 1. Dosya türü otomatik tespiti
    assert RetailExcelAdapter.detect_retail_file_type(SAMPLE_DIR / "mal_kabul_irsaliyeleri.xlsx") == "RETAIL_GOODS_RECEIPT"
    assert RetailExcelAdapter.detect_retail_file_type(SAMPLE_DIR / "gunluk_fire_kayitlari.xlsx") == "RETAIL_SPOILAGE"
    assert RetailExcelAdapter.detect_retail_file_type(SAMPLE_DIR / "gunluk_satislar_kadikoy.xlsx") == "RETAIL_SALES"

    db = adapter_session
    tenant = RetailTenant(id="T-CLEAN-RET", code="CLEAN_RET", name="Temiz Şarküteri")
    db.add(tenant)
    db.flush()
    branch = Branch(
        id="BR-CLEAN-1", tenant_id=tenant.id, code="KDK", name="Kadıköy Şubesi",
        target_daily_turnover=Decimal("30000.00"), is_active=True
    )
    db.add(branch)
    db.commit()

    # 2. Stok yokken satış CSV'si yükle
    sales_csv = tmp_path / "satis_kadikoy.csv"
    sales_csv.write_text(
        "Fiş No;Tarih;Barkod;Stok Kodu;Ürün Adı;Miktar;Birim;Birim Fiyat\n"
        "F-001;2026-12-14;869111222;PEY-01;Ezine Peyniri;3,0;KG;400,00\n"
        "F-002;2026-12-14;869111222;PEY-01;Ezine Peyniri;2,0;KG;400,00\n",
        encoding="utf-8"
    )
    parsed = RetailExcelAdapter.parse_and_validate(sales_csv)
    res_sales = RetailExcelAdapter.commit_to_database(db, parsed, tenant.id, branch.id, imported_by="DesktopUser")

    assert res_sales["committed_receipts_count"] == 2
    assert res_sales["reconciliation_required_count"] == 2
    # Ürün otomatik oluşturuldu (TANIMSIZ_URUN değil)
    prod = db.query(Product).filter(Product.tenant_id == tenant.id, Product.barcode == "869111222").first()
    assert prod is not None
    assert prod.name == "Ezine Peyniri"

    # Briefing: kesinleşmiş ciro 0 ama mutabakat bekleyen 2.000,00 TL şeffaf raporlanır
    br1 = generate_retail_morning_briefing(db, tenant.id, date(2026, 12, 14))
    cs1 = br1["chain_summary"]
    assert cs1["gross_turnover"] == Decimal("0.00")
    assert cs1["reconciliation_required_count"] == 2
    assert cs1["reconciliation_gross_turnover"] == Decimal("2000.00")
    assert cs1["total_reported_gross_turnover"] == Decimal("2000.00")
    assert cs1["total_reported_transaction_count"] == 2
    assert any("Mutabakatı Bekleyen" in a["title"] for a in br1["prioritized_actions"])

    # 3. Mal Kabul / Stok CSV'si yükle -> bekleyen 2 satış otomatik FEFO ile COMPLETED olmalı
    gr_csv = tmp_path / "mal_kabul.csv"
    gr_csv.write_text(
        "irsaliye_no;sube_adi;tarih;barkod;urun_adi;parti_no;skt_tarihi;miktar;birim;kdv_haric_birim_fiyat\n"
        "IRS-101;Kadıköy;2026-12-10;869111222;Ezine Peyniri;LOT-EZN-01;2027-01-15;10;KG;250,00\n",
        encoding="utf-8"
    )
    gr_res = RetailExcelAdapter.parse_and_commit_goods_receipt(
        db, gr_csv, tenant.id, default_branch_id=branch.id, imported_by="DesktopUser"
    )
    assert gr_res["created_batches_count"] == 1
    assert gr_res["reconciled_sales_count"] == 2

    br2 = generate_retail_morning_briefing(db, tenant.id, date(2026, 12, 14))
    cs2 = br2["chain_summary"]
    assert cs2["reconciliation_required_count"] == 0
    assert cs2["receipt_count"] == 2
    assert cs2["gross_turnover"] == Decimal("2000.00")
    # 5 KG * 250 TL = 1250.00 TL gerçek FEFO SMM
    assert cs2["cogs_fefo"] == Decimal("1250.00")

    # 4. Fire CSV'si yükle
    sp_csv = tmp_path / "fire_kayit.csv"
    sp_csv.write_text(
        "sube_adi;tarih;barkod;urun_adi;fire_miktari;birim;birim_maliyet;toplam_kayip_tl;fire_nedeni\n"
        "Kadıköy;2026-12-14;869111222;Ezine Peyniri;0,5;KG;250,00;125,00;BOZULMA\n",
        encoding="utf-8"
    )
    sp_res = RetailExcelAdapter.parse_and_commit_spoilage(
        db, sp_csv, tenant.id, default_branch_id=branch.id, imported_by="DesktopUser"
    )
    assert sp_res["created_spoilage_count"] == 1
    assert sp_res["total_loss_amount"] == Decimal("125.00")
    assert db.query(SpoilageRecord).count() == 1

    br3 = generate_retail_morning_briefing(db, tenant.id, date(2026, 12, 14))
    assert br3["chain_summary"]["direct_spoilage_cost"] == Decimal("125.00")
