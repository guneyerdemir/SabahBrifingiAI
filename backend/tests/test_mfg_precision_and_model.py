"""
Sabah Brifingi AI — Üretim Modülü Veri Modeli ve Hassasiyet Test Paketi (FAZ 7)
PreciseDecimal (NUMERIC / VARCHAR) ve Float sapması engelleme doğrulamaları.
"""
import pytest
from decimal import Decimal
from datetime import date
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.test_safety import TestDatabaseGuard
from backend.app.models.base import Base
from backend.app.models.production import Tenant, UploadBatch, ProductionRecord, DowntimeRecord, OrderRecord
from backend.app.analytics.kpi_engine import (
    calculate_attainment,
    calculate_deviation,
    calculate_scrap_rate,
    calculate_downtime_rate,
    calculate_oee,
    calculate_recipe_variance,
    aggregate_production_metrics,
)


@pytest.fixture
def mfg_db():
    engine, SessionClass = TestDatabaseGuard.create_safe_test_engine()
    Base.metadata.create_all(bind=engine)
    db = SessionClass()
    
    tenant = Tenant(id="T-MFG-TEST", name="Test Üretim Fabrikası")
    batch = UploadBatch(
        id="B-TEST-01",
        tenant_id=tenant.id,
        file_name="test_prod.xlsx",
        file_hash="hash-12345",
        dataset_type="COMBINED"
    )
    db.add(tenant)
    db.add(batch)
    db.commit()

    yield db
    db.close()


class TestMfgModelPrecision:
    """Üretim modellerinin Decimal hassasiyetini doğrulayan testler."""

    def test_production_record_decimal_precision(self, mfg_db):
        rec = ProductionRecord(
            batch_id="B-TEST-01",
            tenant_id="T-MFG-TEST",
            record_date=date(2026, 11, 16),
            machine_code="CNC-01",
            product_code="PR-101",
            planned_qty=Decimal("1500.250"),
            actual_qty=1420.500,  # Float verilse bile PreciseDecimal Decimal'e dönüştürür
            good_qty=Decimal("1380.000"),
            scrap_qty=40.500,
            planned_runtime_min=Decimal("480.00"),
            actual_runtime_min=450.50
        )
        mfg_db.add(rec)
        mfg_db.commit()

        loaded = mfg_db.query(ProductionRecord).filter_by(id=rec.id).first()
        assert isinstance(loaded.planned_qty, Decimal)
        assert loaded.planned_qty == Decimal("1500.250")
        assert isinstance(loaded.actual_qty, Decimal)
        assert loaded.actual_qty == Decimal("1420.500")
        assert isinstance(loaded.scrap_qty, Decimal)
        assert loaded.scrap_qty == Decimal("40.500")
        assert isinstance(loaded.planned_runtime_min, Decimal)
        assert loaded.planned_runtime_min == Decimal("480.00")
        assert isinstance(loaded.actual_runtime_min, Decimal)
        assert loaded.actual_runtime_min == Decimal("450.50")

    def test_downtime_record_decimal_precision(self, mfg_db):
        rec = DowntimeRecord(
            batch_id="B-TEST-01",
            tenant_id="T-MFG-TEST",
            record_date=date(2026, 11, 16),
            machine_code="CNC-01",
            reason="Mekanik Arıza",
            duration_min=75.50  # Float girdi
        )
        mfg_db.add(rec)
        mfg_db.commit()

        loaded = mfg_db.query(DowntimeRecord).filter_by(id=rec.id).first()
        assert isinstance(loaded.duration_min, Decimal)
        assert loaded.duration_min == Decimal("75.50")

    def test_order_record_decimal_precision(self, mfg_db):
        rec = OrderRecord(
            batch_id="B-TEST-01",
            tenant_id="T-MFG-TEST",
            order_no="ORD-999",
            product_code="PR-101",
            order_qty=Decimal("2500.000"),
            delivered_qty=1250.500,
            planned_delivery_date=date(2026, 11, 20)
        )
        mfg_db.add(rec)
        mfg_db.commit()

        loaded = mfg_db.query(OrderRecord).filter_by(id=rec.id).first()
        assert isinstance(loaded.order_qty, Decimal)
        assert loaded.order_qty == Decimal("2500.000")
        assert isinstance(loaded.delivered_qty, Decimal)
        assert loaded.delivered_qty == Decimal("1250.500")


class TestKpiEngineDecimalInteroperability:
    """KPI motorunun hem Decimal hem float hem karışık tiplerle hatasız çalışmasını doğrulayan testler."""

    def test_attainment_with_decimals(self):
        assert calculate_attainment(Decimal("1000.000"), Decimal("720.000")) == 72.0
        assert calculate_attainment(Decimal("1000.000"), 720.0) == 72.0
        assert calculate_attainment(1000.0, Decimal("720.000")) == 72.0

    def test_deviation_with_decimals(self):
        diff, pct = calculate_deviation(Decimal("1000.000"), Decimal("720.000"))
        assert diff == -280.0
        assert pct == -28.0

    def test_scrap_rate_with_decimals(self):
        assert calculate_scrap_rate(Decimal("45.000"), Decimal("500.000")) == 9.0
        assert calculate_scrap_rate(Decimal("0.000"), Decimal("500.000")) == 0.0

    def test_downtime_rate_with_decimals(self):
        assert calculate_downtime_rate(Decimal("75.00"), Decimal("480.00")) == 15.62

    def test_oee_with_decimals(self):
        res = calculate_oee(
            planned_runtime_min=Decimal("480.00"),
            downtime_min=Decimal("60.00"),
            planned_qty=Decimal("1000.000"),
            actual_qty=Decimal("950.000"),
            good_qty=Decimal("920.000")
        )
        assert res["availability_pct"] == 87.5
        assert res["performance_pct"] == 95.0
        assert res["quality_pct"] == 96.84
        assert res["oee_pct"] is not None

    def test_recipe_variance_with_decimals(self):
        res = calculate_recipe_variance(
            standard_qty_per_unit=Decimal("10.500"),
            actual_qty_per_unit=Decimal("12.000"),
            total_produced_qty=Decimal("100.000")
        )
        assert res["variance_per_unit"] == 1.5
        assert res["variance_pct"] == 14.29
        assert res["status"] == "CRITICAL"

    def test_aggregate_production_metrics_mixed_types(self):
        records = [
            {
                "machine_code": "M1",
                "shift": "V1",
                "product_code": "P1",
                "planned_qty": Decimal("1000.000"),
                "actual_qty": 900.0,
                "scrap_qty": Decimal("50.000"),
                "good_qty": 850,
                "planned_runtime_min": Decimal("480.00"),
                "actual_runtime_min": 460.0
            },
            {
                "machine_code": "M1",
                "shift": "V1",
                "product_code": "P1",
                "planned_qty": 500,
                "actual_qty": Decimal("480.000"),
                "scrap_qty": 10.0,
                "good_qty": Decimal("470.000"),
                "planned_runtime_min": 240.0,
                "actual_runtime_min": Decimal("230.00")
            }
        ]
        agg = aggregate_production_metrics(records)
        assert agg["total_planned_qty"] == 1500.0
        assert agg["total_actual_qty"] == 1380.0
        assert agg["total_scrap_qty"] == 60.0
        assert agg["overall_attainment_pct"] == 92.0
