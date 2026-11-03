import os
import pytest
from datetime import date
from backend.app.reporting.briefing_generator import generate_morning_briefing
from backend.app.reporting.pdf_exporter import export_briefing_to_pdf

def test_briefing_generator_7_sections():
    rep_date = date(2026, 10, 2)
    prod_records = [
        {"machine_code": "ENJ-1", "shift": "V1", "product_code": "P1", "planned_qty": 2000, "actual_qty": 1800, "scrap_qty": 50, "good_qty": 1750}
    ]
    downtime_records = [
        {"machine_code": "ENJ-1", "category": "UNPLANNED", "reason": "Sıcaklık Arızası", "duration_min": 40}
    ]
    order_records = [
        {"order_no": "SIP-1", "customer_name": "Test Müşteri", "product_code": "P1", "order_qty": 1000, "delivered_qty": 1000, "planned_delivery_date": rep_date}
    ]

    briefing = generate_morning_briefing(rep_date, prod_records, downtime_records, order_records, "Örnek Fabrika")
    
    # 7 Temel bölümün varlığını doğrula
    assert briefing["report_date"] == "2026-10-02"
    assert "executive_summary" in briefing
    assert len(briefing["executive_summary"]) > 20
    assert "production_section" in briefing
    assert "downtime_section" in briefing
    assert "quality_section" in briefing
    assert "order_risk_section" in briefing
    assert "priorities_section" in briefing
    assert "data_quality_notes" in briefing
    assert len(briefing["kpis"]) >= 4

def test_pdf_export_offline(tmp_path):
    rep_date = date(2026, 10, 2)
    briefing = generate_morning_briefing(rep_date, [], [], [], "Test Fabrikası")
    pdf_out = str(tmp_path / "test_briefing.pdf")
    
    res_path = export_briefing_to_pdf(briefing, pdf_out)
    assert os.path.exists(res_path)
    assert os.path.getsize(res_path) > 1000 # Geçerli PDF boyutu
