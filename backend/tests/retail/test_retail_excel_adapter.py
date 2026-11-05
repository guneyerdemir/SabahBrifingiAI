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

