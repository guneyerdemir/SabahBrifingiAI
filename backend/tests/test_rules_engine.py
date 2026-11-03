import pytest
from backend.app.analytics.rules_engine import evaluate_deviations_and_actions

def test_rules_engine_critical_attainment():
    prod_summary = {
        "overall_attainment_pct": 78.5, # < 85% Kritik
        "deviation_qty": -450.0,
        "total_planned_qty": 2000.0,
        "total_actual_qty": 1550.0,
        "overall_scrap_pct": 2.1,
        "machines": [{"machine_code": "M1", "attainment_pct": 70.0}]
    }
    downtime_summary = {"unplanned_downtime_min": 20, "top_downtime_machines": [], "pareto_causes": []}
    order_summary = {"late_orders": [], "due_today_orders": []}
    data_quality = {"score_pct": 95, "notes": []}

    alerts, actions = evaluate_deviations_and_actions(prod_summary, downtime_summary, order_summary, data_quality)
    critical_alerts = [a for a in alerts if a["severity"] == "CRITICAL"]
    assert len(critical_alerts) >= 1
    assert any("Üretim Gerçekleşme Sapması" in a["title"] for a in critical_alerts)
    assert any("Üretim Açığı" in act["title"] for act in actions)
    assert actions[0]["assigned_role"] == "Üretim Müdürü"
    assert actions[0]["priority"] == "P1_URGENT"

def test_rules_engine_critical_scrap_and_downtime():
    prod_summary = {
        "overall_attainment_pct": 94.0,
        "overall_scrap_pct": 4.8, # > 3.5% Kritik fire
        "total_scrap_qty": 120.0,
        "machines": [],
        "top_scrap_products": [{"product_code": "P-101", "scrap_pct": 6.2}]
    }
    downtime_summary = {
        "unplanned_downtime_min": 120, # > 60 dk Kritik duruş
        "pareto_causes": [{"reason": "Motor Arızası", "total_duration_min": 120}],
        "top_downtime_machines": [{"machine_code": "M-3", "downtime_count": 4, "total_downtime_min": 120}] # Kronik
    }
    order_summary = {
        "late_orders": [{"order_no": "ORD-99", "customer_name": "ABC A.Ş."}],
        "due_today_orders": []
    }
    data_quality = {"score_pct": 90, "notes": []}

    alerts, actions = evaluate_deviations_and_actions(prod_summary, downtime_summary, order_summary, data_quality)
    
    # Tüm kritik kategorilerden uyarı gelmeli
    severities = [a["severity"] for a in alerts]
    assert "CRITICAL" in severities
    assert any(a["category"] == "QUALITY" for a in alerts)
    assert any(a["category"] == "DOWNTIME" for a in alerts)
    assert any(a["category"] == "ORDER" for a in alerts)
    
    # Aksiyonlarda P1 öncelikleri bulunmalı
    p1_actions = [act for act in actions if act["priority"] == "P1_URGENT"]
    assert len(p1_actions) >= 2
