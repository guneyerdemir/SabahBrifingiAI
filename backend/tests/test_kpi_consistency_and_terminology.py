"""
Sabah Brifingi AI — KPI Hesaplama, Gösterge Paneli ve Terminoloji Tutarlılığı Testleri (FAZ 6)
"""
import pytest
from decimal import Decimal
from datetime import date, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.types import UnitConverter
from backend.app.core.test_safety import TestDatabaseGuard
from backend.app.analytics.retail_kpi_engine import calculate_branch_daily_kpis
from backend.app.reporting.retail_briefing_generator import generate_retail_morning_briefing
from backend.app.models.retail import RetailTenant, Branch, SalesTransaction
from scripts.generate_comprehensive_test_package import generate_comprehensive_test_data


class TestTurkishCurrencyAndNumberFormatting:
    """Türkçe para birimi ve sayısal formatlama testleri."""

    def test_format_currency_tr_standard(self):
        assert UnitConverter.format_currency_tr(Decimal("70000.00")) == "70.000,00 TL"
        assert UnitConverter.format_currency_tr(Decimal("1250.50")) == "1.250,50 TL"
        assert UnitConverter.format_currency_tr(Decimal("0.00")) == "0,00 TL"
        assert UnitConverter.format_currency_tr(None) == "0,00 TL"
        assert UnitConverter.format_currency_tr(55000) == "55.000,00 TL"

    def test_format_number_tr(self):
        assert UnitConverter.format_number_tr(Decimal("40000"), decimals=0) == "40.000"
        assert UnitConverter.format_number_tr(Decimal("1234.567"), decimals=2) == "1.234,57"
        assert UnitConverter.format_number_tr(Decimal("1234.567"), decimals=3) == "1.234,567"
        assert UnitConverter.format_number_tr(None) == "0"


class TestKpiTerminologyAndTargetConsistency:
    """Karar destek dili ve zincir/şube hedef tutarlılığı testleri."""

    @pytest.fixture
    def setup_data(self):
        engine, SessionClass = TestDatabaseGuard.create_safe_test_engine()
        session = SessionClass()
        generate_comprehensive_test_data(target_engine=engine, target_session=session)
        yield session
        session.close()

    def test_branch_kpi_metrics_contain_decision_support_terms(self, setup_data):
        db = setup_data
        ref_date = date.today() - timedelta(days=1)
        kpi = calculate_branch_daily_kpis(db, "BR-KDK", ref_date)

        # Karar Destek Dili Alanları
        assert "transaction_count" in kpi
        assert "average_transaction_amount" in kpi
        assert "gross_turnover_formatted" in kpi
        assert "average_transaction_amount_formatted" in kpi

        # Geriye dönük uyumluluk (Legacy Keys)
        assert kpi["transaction_count"] == kpi["receipt_count"]
        assert kpi["average_transaction_amount"] == kpi["average_basket_size"]

        # Format doğrulaması
        assert "TL" in kpi["gross_turnover_formatted"]
        assert "TL" in kpi["average_transaction_amount_formatted"]

    def test_chain_target_reconciliation(self, setup_data):
        db = setup_data
        ref_date = date.today() - timedelta(days=1)
        briefing = generate_retail_morning_briefing(db, "T-RET", ref_date)

        chain = briefing["chain_summary"]
        branches = briefing["branches"]
        missing = briefing["missing_branches"]

        # Kadıköy raporlayan şube olarak branches listesinde
        kdk = next(b for b in branches if b["branch_code"] == "KADIKOY")
        assert kdk["target_turnover"] == Decimal("55000.00")
        assert kdk["target_turnover_formatted"] == "55.000,00 TL"

        # Beşiktaş ve Bakırköy veri gecikmesi nedeniyle missing_branches listesinde yer alır
        bsk = next(m for m in missing if m["branch_code"] == "BESIKTAS")
        bkr = next(m for m in missing if m["branch_code"] == "BAKIRKOY")

        assert bsk["target_turnover"] == Decimal("40000.00")
        assert bkr["target_turnover"] == Decimal("35000.00")

        # Raporlanan şubelerin hedefi (Kadıköy: 55.000 TL)
        assert chain["reported_target_turnover"] == Decimal("55000.00")
        assert chain["reported_target_turnover_formatted"] == "55.000,00 TL"

        # Tüm şubeler dahil toplam zincir bütçe hedefi: 55.000 + 40.000 + 35.000 = 130.000 TL
        assert chain["total_chain_target"] == Decimal("130000.00")
        assert chain["total_chain_target_formatted"] == "130.000,00 TL"

        # Raporlanan şubeler gerçekleşme oranı deterministik doğrulanmalı
        expected_att = UnitConverter.round_currency(
            (chain["gross_turnover"] / chain["reported_target_turnover"]) * Decimal("100.00")
        )
        assert chain["attainment_pct"] == expected_att

    def test_executive_briefing_terminology_clean(self, setup_data):
        db = setup_data
        ref_date = date.today() - timedelta(days=1)
        briefing = generate_retail_morning_briefing(db, "T-RET", ref_date)

        chain = briefing["chain_summary"]
        assert "transaction_count" in chain
        assert "average_transaction_amount" in chain
        assert chain["transaction_count"] == chain["receipt_count"]
        assert chain["average_transaction_amount"] == chain["average_basket_size"]

        # Aksiyon metinlerinde POS/Kasa terminolojisi olmamalı
        for act in briefing.get("prioritized_actions", []):
            assert "kasa trafiği" not in act.get("action", "").lower()
