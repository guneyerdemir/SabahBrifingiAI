import pytest
from datetime import date
from backend.app.analytics.kpi_engine import (
    calculate_attainment,
    calculate_deviation,
    calculate_scrap_rate,
    calculate_downtime_rate,
    calculate_otif,
    calculate_oee,
    calculate_recipe_variance,
    aggregate_production_metrics,
    aggregate_downtime_metrics,
    aggregate_order_metrics,
    evaluate_data_quality
)

def test_calculate_attainment_normal():
    # Normal durum: 2000 planlandı, 1800 gerçekleşti -> %90.0
    res = calculate_attainment(2000, 1800)
    assert res == 90.0

def test_calculate_attainment_zero_or_negative_planned():
    # Planlanan 0 veya negatif ise sıfıra bölünme hatası vermemeli, None dönmeli
    assert calculate_attainment(0, 100) is None
    assert calculate_attainment(-50, 100) is None
    assert calculate_attainment(None, 100) is None
    assert calculate_attainment(100, None) is None

def test_calculate_deviation():
    diff, pct = calculate_deviation(1000, 850)
    assert diff == -150.0
    assert pct == -15.0

    diff2, pct2 = calculate_deviation(0, 100)
    assert diff2 == 100.0
    assert pct2 is None # Sıfıra bölünmez

def test_calculate_scrap_rate():
    # 50 fire, 1000 toplam üretim -> %5.0
    assert calculate_scrap_rate(50, 1000) == 5.0
    assert calculate_scrap_rate(0, 1000) == 0.0
    assert calculate_scrap_rate(50, 0) is None
    assert calculate_scrap_rate(50, None) is None

def test_calculate_downtime_rate():
    # 48 dk duruş, 480 dk planlanan çalışma -> %10.0
    assert calculate_downtime_rate(48, 480) == 10.0
    assert calculate_downtime_rate(60, 0) is None

def test_calculate_otif():
    # 8 sevk edilen, 10 vadesi gelen -> %80.0
    assert calculate_otif(8, 10) == 80.0
    assert calculate_otif(5, 0) is None

def test_aggregate_production_metrics():
    records = [
        {"machine_code": "M1", "shift": "V1", "product_code": "P1", "planned_qty": 1000, "actual_qty": 900, "scrap_qty": 45, "good_qty": 855},
        {"machine_code": "M2", "shift": "V1", "product_code": "P2", "planned_qty": 500, "actual_qty": 500, "scrap_qty": 10, "good_qty": 490},
    ]
    summary = aggregate_production_metrics(records)
    assert summary["total_planned_qty"] == 1500
    assert summary["total_actual_qty"] == 1400
    assert summary["total_scrap_qty"] == 55
    assert summary["overall_attainment_pct"] == round((1400 / 1500) * 100, 2) # %93.33
    assert len(summary["machines"]) == 2
    assert len(summary["shifts"]) == 1

def test_aggregate_downtime_metrics():
    downtimes = [
        {"machine_code": "M1", "category": "UNPLANNED", "reason": "Motor Arızası", "duration_min": 60},
        {"machine_code": "M1", "category": "UNPLANNED", "reason": "Motor Arızası", "duration_min": 30},
        {"machine_code": "M2", "category": "SETUP", "reason": "Kalıp Değişimi", "duration_min": 45},
    ]
    summary = aggregate_downtime_metrics(downtimes, planned_runtime_min=960)
    assert summary["total_downtime_min"] == 135
    assert summary["unplanned_downtime_min"] == 90
    assert summary["pareto_causes"][0]["reason"] == "Motor Arızası"
    assert summary["pareto_causes"][0]["total_duration_min"] == 90
    assert summary["pareto_causes"][0]["frequency"] == 2

def test_aggregate_order_metrics():
    ref_date = date(2026, 10, 3)
    orders = [
        {"order_no": "ORD-1", "customer_name": "C1", "order_qty": 100, "delivered_qty": 50, "planned_delivery_date": date(2026, 10, 1)}, # Gecikmiş
        {"order_no": "ORD-2", "customer_name": "C2", "order_qty": 200, "delivered_qty": 200, "planned_delivery_date": date(2026, 10, 2)}, # Zamanında
        {"order_no": "ORD-3", "customer_name": "C3", "order_qty": 150, "delivered_qty": 0, "planned_delivery_date": date(2026, 10, 3)}, # Bugün teslim
    ]
    summary = aggregate_order_metrics(orders, reference_date=ref_date)
    assert summary["total_orders"] == 3
    assert len(summary["late_orders"]) == 1
    assert summary["late_orders"][0]["order_no"] == "ORD-1"
    assert len(summary["due_today_orders"]) == 1
    assert summary["otif_pct"] == 50.0 # 2 vadesi gelenden 1'i tamamlandı

def test_calculate_oee():
    # 480 dk planlanan, 48 dk duruş -> %90 Kullanılabilirlik
    # 1000 planlanan, 950 fiili -> %95 Performans
    # 950 fiili, 902.5 sağlam -> %95 Kalite
    # OEE = 0.90 * 0.95 * 0.95 * 100 = %81.225 -> %81.22
    res = calculate_oee(
        planned_runtime_min=480,
        downtime_min=48,
        planned_qty=1000,
        actual_qty=950,
        good_qty=902.5,
        scrap_qty=47.5
    )
    assert res["availability_pct"] == 90.0
    assert res["performance_pct"] == 95.0
    assert res["quality_pct"] == 95.0
    assert res["oee_pct"] == 81.22

def test_calculate_recipe_variance():
    # Standart: 10.0 kg, Fiili: 11.5 kg -> +%15 sapma (Kritik)
    res = calculate_recipe_variance(10.0, 11.5, total_produced_qty=100)
    assert res["variance_pct"] == 15.0
    assert res["variance_per_unit"] == 1.5
    assert res["total_excess_qty"] == 150.0
    assert res["status"] == "CRITICAL"

    # Standart: 10.0 kg, Fiili: 9.7 kg -> -%3 sapma (Tasarruf)
    res_save = calculate_recipe_variance(10.0, 9.7)
    assert res_save["variance_pct"] == -3.0
    assert res_save["status"] == "SAVING"
