"""
SabahBrifingiAI — Otomatik KPI Doğrulama ve Matematiksel Hassasiyet Test Paketi
Python `Decimal` ve deterministik test verileri üzerinden tüm KPI formüllerini,
tolerans sınırlarını ve veri güvenliği kontrollerini doğrular.
"""

from decimal import Decimal
from datetime import date, timedelta
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.app.models.base import Base
from backend.app.models.retail import RetailTenant, Branch, ProductBatch, SalesTransaction, SpoilageRecord
from backend.app.models.production import Tenant as MfgTenant, ProductionRecord, DowntimeRecord, OrderRecord
from backend.app.analytics.kpi_engine import (
    calculate_attainment, calculate_scrap_rate, calculate_downtime_rate, calculate_otif
)
from backend.app.analytics.retail_kpi_engine import (
    calculate_sales_gross_profit, calculate_operational_gross_profit, allocate_sales_item_fefo
)
from backend.app.reporting.retail_briefing_generator import generate_retail_morning_briefing
from scripts.generate_comprehensive_test_package import generate_comprehensive_test_data


@pytest.fixture(scope="module")
def db_session():
    # Canlı veritabanından tamamen izole in-memory SQLite oturumu
    test_engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(bind=test_engine)
    TestSession = sessionmaker(bind=test_engine)
    db = TestSession()
    generate_comprehensive_test_data(target_engine=test_engine, target_session=db)
    yield db
    db.close()
    test_engine.dispose()


def test_retail_kpi_mathematical_precision(db_session):
    """Perakende ciro, KDV, FEFO maliyet ve operasyonel kârın kuruşu kuruşuna denkliğini doğrular."""
    target_date = date.today() - timedelta(days=1)
    briefing = generate_retail_morning_briefing(db_session, "T-RET", target_date)
    
    summary = briefing["chain_summary"]
    gross_turnover = Decimal(str(summary["gross_turnover"]))
    net_sales = Decimal(str(summary["net_sales_ex_vat"]))
    vat_amount = Decimal(str(summary["vat_amount"]))
    cogs_fefo = Decimal(str(summary["cogs_fefo"]))
    sales_gross_profit = Decimal(str(summary["sales_gross_profit"]))
    spoilage = Decimal(str(summary["direct_spoilage_cost"]))
    operational_gross_profit = Decimal(str(summary["operational_gross_profit"]))

    # 1. KDV dahil = KDV hariç + KDV tutarı toleransı (<0.02 TL)
    assert abs(gross_turnover - (net_sales + vat_amount)) < Decimal("0.02")

    # 2. Satış Brüt Kârı = Net Satış - FEFO Maliyet
    assert abs(sales_gross_profit - (net_sales - cogs_fefo)) < Decimal("0.02")

    # 3. Operasyonel Kâr = Satış Brüt Kârı - Fire Tutarı
    assert abs(operational_gross_profit - (sales_gross_profit - spoilage)) < Decimal("0.02")


def test_manufacturing_kpi_formulas():
    """Üretim KPI motorunun gerçekleşme, fire ve OTIF oranlarını doğrular."""
    # 1. Attainment
    assert calculate_attainment(1000.0, 720.0) == 72.0
    assert calculate_attainment(500.0, 500.0) == 100.0
    assert calculate_attainment(None, 500.0) is None
    assert calculate_attainment(0.0, 500.0) is None

    # 2. Scrap Rate
    assert calculate_scrap_rate(42.0, 280.0) == 15.0
    assert calculate_scrap_rate(0.0, 500.0) == 0.0
    assert calculate_scrap_rate(10.0, 0.0) is None

    # 3. Downtime Rate
    assert calculate_downtime_rate(120.0, 480.0) == 25.0

    # 4. OTIF (On-Time In-Full)
    assert calculate_otif(1, 2) == 50.0
    assert calculate_otif(5, 5) == 100.0
    assert calculate_otif(0, 0) is None


def test_cross_tenant_isolation(db_session):
    """Farklı kiracıların verilerinin sorgularda kesinlikle izole olduğunu kanıtlar."""
    ret_batches = db_session.query(ProductBatch).filter(ProductBatch.tenant_id == "T-RET").all()
    batch_ids = [b.id for b in ret_batches]
    
    # T-OTHER kiracısına ait parti kesinlikle T-RET sonuçlarında yer almamalıdır
    assert "LOT-OTHER-99" not in batch_ids

    # T-RET sorgusu ile T-OTHER ID'si çekilmek istenirse None dönmelidir
    leaked = db_session.query(ProductBatch).filter(
        ProductBatch.tenant_id == "T-RET",
        ProductBatch.id == "LOT-OTHER-99"
    ).first()
    assert leaked is None


def test_ai4i_downtime_mapping(db_session):
    """UCI AI4I veri setinden türetilen makine arıza kaydının doğruluğunu inceler."""
    dt = db_session.query(DowntimeRecord).filter_by(id="DT-AI4I-01").first()
    assert dt is not None
    assert dt.category == "UNPLANNED"
    assert "HDF" in dt.reason
    assert dt.duration_min == 120.0

