import pytest
from datetime import date
from backend.app.reporting.email_dispatcher import EmailDispatcher, SmtpSettings
from backend.app.reporting.pdf_exporter import generate_briefing_pdf_bytes


def test_email_dispatcher_generate_html_body():
    dispatcher = EmailDispatcher()
    kpis = {
        "attainment_pct": 94.2,
        "scrap_pct": 2.1,
        "downtime_minutes": 45.0,
        "otif_pct": 98.0,
    }
    html = dispatcher.generate_html_body(
        report_date=date(2026, 10, 2),
        kpis=kpis,
        alerts_count=2,
        actions_count=3,
    )
    assert "SABAH BRİFİNGİ AI" in html
    assert "%94.2" in html
    assert "%2.1" in html
    assert "45 dk" in html
    assert "2 adet uyarı" in html
    assert "02.10.2026" in html


def test_generate_briefing_pdf_bytes():
    dummy_briefing = {
        "report_date": "2026-10-02",
        "title": "Test Fabrika — Sabah Brifingi",
        "generated_at": "2026-10-02T07:00:00",
        "executive_summary": "Test yönetici özeti maddeleri burada yer alır.",
        "ai_narrative": None,
        "overall_attainment_pct": 92.5,
        "overall_scrap_pct": 2.8,
        "overall_downtime_pct": 4.1,
        "total_planned_qty": 10000,
        "total_actual_qty": 9250,
        "total_scrap_qty": 260,
        "total_downtime_min": 120,
        "critical_alerts_count": 1,
        "warning_alerts_count": 2,
        "open_actions_count": 2,
        "kpis": [],
        "production_section": {"machines": []},
        "downtime_section": {"pareto_causes": []},
        "order_risk_section": {"late_orders": []},
        "priorities_section": [
            {
                "title": "ENJ-02 Sıcaklık Kontrolü",
                "description": "Termokupl arızası giderilecek",
                "assigned_role": "Bakım Şefi",
                "priority": "P1_URGENT",
                "verification_method": "Kalibrasyon testi"
            }
        ],
        "data_quality_notes": {},
        "alerts": []
    }
    pdf_bytes = generate_briefing_pdf_bytes(dummy_briefing)
    assert isinstance(pdf_bytes, bytes)
    assert len(pdf_bytes) > 1000
    assert pdf_bytes.startswith(b"%PDF")


def test_smtp_connection_failure_handling():
    # Geçersiz bir SMTP sunucusuna bağlanıldığında exception fırlatılmadan temiz hata dönmeli
    invalid_cfg = SmtpSettings(
        enabled=True,
        smtp_server="127.0.0.1",
        smtp_port=19999,  # Kapalı port
        timeout_seconds=1
    )
    dispatcher = EmailDispatcher(invalid_cfg)
    res = dispatcher.test_connection(invalid_cfg)
    assert res["success"] is False
    assert res["code"] == 500
    assert "SMTP Bağlantı Hatası" in res["message"]
