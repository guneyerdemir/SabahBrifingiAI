from typing import Dict, List, Any, Optional
from datetime import date, datetime
import json

from backend.app.analytics.kpi_engine import (
    aggregate_production_metrics,
    aggregate_downtime_metrics,
    aggregate_order_metrics,
    evaluate_data_quality,
    calculate_oee
)
from backend.app.analytics.rules_engine import evaluate_deviations_and_actions
from backend.app.models.production import Tenant, ProductionRecord, DowntimeRecord, OrderRecord
from backend.app.models.report import DailyReport, KpiResult, AlertItem, ActionItem
from backend.app.reporting.ai_assistant import generate_ai_narrative
from sqlalchemy.orm import Session

def generate_morning_briefing(
    report_date: date,
    production_records: List[Dict[str, Any]],
    downtime_records: List[Dict[str, Any]],
    order_records: List[Dict[str, Any]],
    tenant_name: str = "Fabrika",
    custom_thresholds: Optional[Dict[str, float]] = None,
    ai_narrative: Optional[str] = None
) -> Dict[str, Any]:
    """
    Belirli bir üretim günü için 7 ana bölümden oluşan
    eksiksiz Sabah Brifingi Raporunu oluşturur.
    """
    # 1. Analitik Hesaplamalar
    prod_summary = aggregate_production_metrics(production_records)
    downtime_summary = aggregate_downtime_metrics(downtime_records, prod_summary.get("planned_runtime_min"))

    # OEE Hesaplaması (Duruş ve üretim verilerinin konsolidasyonu)
    if prod_summary.get("overall_oee_pct") is None and prod_summary.get("planned_runtime_min"):
        oee_res = calculate_oee(
            prod_summary.get("planned_runtime_min"),
            downtime_summary.get("total_downtime_min"),
            prod_summary.get("total_planned_qty"),
            prod_summary.get("total_actual_qty"),
            prod_summary.get("total_good_qty"),
            prod_summary.get("total_scrap_qty")
        )
        prod_summary["overall_oee_pct"] = oee_res["oee_pct"]
        prod_summary["overall_availability_pct"] = oee_res["availability_pct"]
        prod_summary["overall_performance_pct"] = oee_res["performance_pct"]
        prod_summary["overall_quality_pct"] = oee_res["quality_pct"]

    order_summary = aggregate_order_metrics(order_records, reference_date=report_date)
    data_quality = evaluate_data_quality(production_records, downtime_records, order_records)
    
    # 2. Kural ve Sapma Motoru
    alerts, priorities = evaluate_deviations_and_actions(
        prod_summary, downtime_summary, order_summary, data_quality, custom_thresholds
    )
    
    # 3. Kural Tabanlı Yönetici Özeti (İlk 5 Kritik Bulgu)
    bullet_points = []
    
    # Madde 1: Üretim Gerçekleşmesi
    att = prod_summary.get("overall_attainment_pct")
    p_qty = prod_summary.get("total_planned_qty")
    a_qty = prod_summary.get("total_actual_qty")
    if att is not None and p_qty is not None and a_qty is not None:
        if att >= 95.0:
            bullet_points.append(f"✅ Üretim Hedefi Başarılı: Planlanan {p_qty:,.0f} adede karşılık {a_qty:,.0f} adet üretildi (Gerçekleşme: %{att}).")
        elif att >= 85.0:
            bullet_points.append(f"⚠️ Üretim Hedefin Altında: Planlanan {p_qty:,.0f} adede karşılık {a_qty:,.0f} adet üretildi (Gerçekleşme: %{att}).")
        else:
            bullet_points.append(f"🚨 Kritik Üretim Açığı: Planlanan {p_qty:,.0f} adede karşılık yalnızca {a_qty:,.0f} adet üretilebildi (Gerçekleşme: %{att}, Eksik: {(p_qty - a_qty):,.0f} adet).")
    elif a_qty is not None:
        bullet_points.append(f"ℹ️ Dün toplam {a_qty:,.0f} adet üretim yapıldı (Planlanan hedef verisi girilmemiş).")
    else:
        bullet_points.append("ℹ️ Üretim adedi verisi bulunmuyor.")

    # Madde 2: Fire Durumu
    scr_pct = prod_summary.get("overall_scrap_pct")
    scr_qty = prod_summary.get("total_scrap_qty")
    if scr_pct is not None:
        if scr_pct > 3.5:
            bullet_points.append(f"🚨 Yüksek Fire Riski: Fire oranı %{scr_pct} ile kritik eşiği aştı (Toplam fire: {scr_qty:,.0f} adet).")
        else:
            bullet_points.append(f"✅ Fire Oranı Kontrol Altında: Günlük fire oranı %{scr_pct} ({scr_qty:,.0f} adet).")
            
    # Madde 3: Duruşlar ve Arızalar
    tot_downtime = downtime_summary.get("total_downtime_min", 0.0)
    pareto = downtime_summary.get("pareto_causes", [])
    if tot_downtime > 0:
        top_reason = pareto[0]["reason"] if pareto else "Bilinmeyen Arıza"
        top_reason_dur = pareto[0]["total_duration_min"] if pareto else tot_downtime
        bullet_points.append(f"⏱️ Toplam {tot_downtime:.0f} dk duruş yaşandı. En büyük kayıp nedeni: '{top_reason}' ({top_reason_dur:.0f} dk).")
    else:
        bullet_points.append("✅ Dün kayda geçen herhangi bir makine duruşu bulunmuyor.")

    # Madde 4: OEE ve Ekipman Verimliliği
    oee_pct = prod_summary.get("overall_oee_pct")
    if oee_pct is not None:
        if oee_pct >= 85.0:
            bullet_points.append(f"🌟 Dünya Standardında OEE: Genel Ekipman Etkinliği %{oee_pct:.1f} ile mükemmel seviyede.")
        elif oee_pct >= 70.0:
            bullet_points.append(f"⚙️ OEE Göstergesi: Genel Ekipman Etkinliği %{oee_pct:.1f} (Dünya standardı hedefi: %85).")
        else:
            bullet_points.append(f"🚨 Düşük OEE Uyarısı: Genel Ekipman Etkinliği %{oee_pct:.1f} seviyesinde kaldı (Darboğaz mevcuttur).")

    # Madde 5: Sipariş Riskleri
    late_orders = order_summary.get("late_orders", [])
    due_today = order_summary.get("due_today_orders", [])
    if late_orders:
        bullet_points.append(f"🚨 {len(late_orders)} siparişin teslim tarihi geçti (En kritik: {late_orders[0]['order_no']} - {late_orders[0]['customer_name']}).")
    elif due_today:
        bullet_points.append(f"📦 Bugün teslimatı planlanan {len(due_today)} adet sipariş bulunuyor.")
    else:
        bullet_points.append("✅ Teslim tarihi geçmiş veya acil risk taşıyan sipariş bulunmuyor.")

    # Madde 6: Genel Durum ve Öncelik Sayısı
    crit_count = sum(1 for a in alerts if a["severity"] == "CRITICAL")
    if crit_count > 0:
        bullet_points.append(f"⚡ Bugün fabrika yönetiminin derhal müdahale etmesi gereken {crit_count} kritik sapma ve {len(priorities)} öncelikli aksiyon belirlendi.")
    else:
        bullet_points.append("👍 Operasyonel göstergeler genel olarak belirlenen tolerans aralıklarında seyrediyor.")

    executive_summary_text = "\n".join(bullet_points)
    
    # 4. Standardize KPI Listesi (Rapor ve Veritabanı için)
    kpis = [
        {
            "metric_key": "overall_attainment_pct",
            "metric_name": "Üretim Hedefi Gerçekleşme Oranı",
            "category": "PRODUCTION",
            "metric_value": prod_summary.get("overall_attainment_pct"),
            "target_value": 100.0,
            "deviation_value": prod_summary.get("deviation_pct"),
            "unit": "%",
            "formula_repr": "(Gerçekleşen / Planlanan) * 100",
            "data_adequacy": "FULL" if prod_summary.get("overall_attainment_pct") is not None else "INSUFFICIENT"
        },
        {
            "metric_key": "overall_scrap_pct",
            "metric_name": "Fire / Iskarta Oranı",
            "category": "QUALITY",
            "metric_value": prod_summary.get("overall_scrap_pct"),
            "target_value": 2.5,
            "deviation_value": round((prod_summary.get("overall_scrap_pct") or 0) - 2.5, 2) if prod_summary.get("overall_scrap_pct") is not None else None,
            "unit": "%",
            "formula_repr": "(Fire / Toplam Üretim) * 100",
            "data_adequacy": "FULL" if prod_summary.get("overall_scrap_pct") is not None else "INSUFFICIENT"
        },
        {
            "metric_key": "overall_oee_pct",
            "metric_name": "Genel Ekipman Etkinliği (OEE)",
            "category": "EFFICIENCY",
            "metric_value": prod_summary.get("overall_oee_pct"),
            "target_value": 85.0,
            "deviation_value": round((prod_summary.get("overall_oee_pct") or 0) - 85.0, 2) if prod_summary.get("overall_oee_pct") is not None else None,
            "unit": "%",
            "formula_repr": "(Kullanılabilirlik x Performans x Kalite)",
            "data_adequacy": "FULL" if prod_summary.get("overall_oee_pct") is not None else "PARTIAL"
        },
        {
            "metric_key": "total_downtime_min",
            "metric_name": "Toplam Duruş Süresi",
            "category": "DOWNTIME",
            "metric_value": downtime_summary.get("total_downtime_min"),
            "target_value": 60.0,
            "deviation_value": round(downtime_summary.get("total_downtime_min", 0.0) - 60.0, 1),
            "unit": "dk",
            "formula_repr": "Toplam Duruş Dakikası",
            "data_adequacy": "FULL"
        },
        {
            "metric_key": "otif_pct",
            "metric_name": "Zamanında ve Eksiksiz Sevkiyat (OTIF)",
            "category": "DELIVERY",
            "metric_value": order_summary.get("otif_pct"),
            "target_value": 95.0,
            "deviation_value": round((order_summary.get("otif_pct") or 0) - 95.0, 2) if order_summary.get("otif_pct") is not None else None,
            "unit": "%",
            "formula_repr": "(Zamanında Sevk / Vadesi Gelen) * 100",
            "data_adequacy": "FULL" if order_summary.get("otif_pct") is not None else "PARTIAL"
        }
    ]

    return {
        "report_date": str(report_date),
        "title": f"{tenant_name} — Sabah Brifingi ({report_date.strftime('%d.%m.%Y')})",
        "generated_at": datetime.utcnow().isoformat(),
        "executive_summary": executive_summary_text,
        "ai_narrative": ai_narrative,
        "overall_attainment_pct": prod_summary.get("overall_attainment_pct"),
        "overall_scrap_pct": prod_summary.get("overall_scrap_pct"),
        "overall_oee_pct": prod_summary.get("overall_oee_pct"),
        "overall_downtime_pct": downtime_summary.get("downtime_rate_pct"),
        "total_planned_qty": prod_summary.get("total_planned_qty"),
        "total_actual_qty": prod_summary.get("total_actual_qty"),
        "total_scrap_qty": prod_summary.get("total_scrap_qty"),
        "total_downtime_min": downtime_summary.get("total_downtime_min"),
        "recipe_variances": prod_summary.get("recipe_variances", []),
        "critical_alerts_count": sum(1 for a in alerts if a["severity"] == "CRITICAL"),
        "warning_alerts_count": sum(1 for a in alerts if a["severity"] == "WARNING"),
        "open_actions_count": len(priorities),
        # Bölüm detayları
        "kpis": kpis,
        "production_section": prod_summary,
        "downtime_section": downtime_summary,
        "quality_section": {
            "overall_scrap_pct": prod_summary.get("overall_scrap_pct"),
            "total_scrap_qty": prod_summary.get("total_scrap_qty"),
            "top_scrap_products": prod_summary.get("top_scrap_products", [])
        },
        "order_risk_section": order_summary,
        "priorities_section": priorities,
        "data_quality_notes": data_quality,
        "alerts": alerts
    }


def generate_and_save_report_from_db(
    db: Session,
    report_date: date,
    use_ai: bool = False,
    custom_thresholds: Optional[Dict[str, float]] = None
) -> Dict[str, Any]:
    """
    Veritabanındaki kayıtlardan Sabah Brifingi raporunu üretir ve DailyReport tablosuna kaydeder.
    """
    tenant = db.query(Tenant).first()
    if not tenant:
        tenant = Tenant(name="Varsayılan Fabrika")
        db.add(tenant)
        db.commit()
        db.refresh(tenant)

    prods = db.query(ProductionRecord).filter(ProductionRecord.record_date == report_date).all()
    downs = db.query(DowntimeRecord).filter(DowntimeRecord.record_date == report_date).all()
    orders = db.query(OrderRecord).all()

    prod_dicts = [{
        "record_date": p.record_date,
        "shift": p.shift,
        "work_center": p.work_center,
        "machine_code": p.machine_code,
        "product_code": p.product_code,
        "product_name": p.product_name,
        "planned_qty": p.planned_qty,
        "actual_qty": p.actual_qty,
        "good_qty": p.good_qty,
        "scrap_qty": p.scrap_qty,
        "planned_runtime_min": p.planned_runtime_min,
        "actual_runtime_min": p.actual_runtime_min
    } for p in prods]

    down_dicts = [{
        "record_date": d.record_date,
        "shift": d.shift,
        "machine_code": d.machine_code,
        "category": d.category,
        "reason": d.reason,
        "duration_min": d.duration_min
    } for d in downs]

    order_dicts = [{
        "order_no": o.order_no,
        "customer_name": o.customer_name,
        "product_code": o.product_code,
        "order_qty": o.order_qty,
        "delivered_qty": o.delivered_qty,
        "planned_delivery_date": o.planned_delivery_date,
        "actual_delivery_date": o.actual_delivery_date,
        "status": o.status
    } for o in orders]

    briefing = generate_morning_briefing(
        report_date=report_date,
        production_records=prod_dicts,
        downtime_records=down_dicts,
        order_records=order_dicts,
        tenant_name=tenant.name,
        custom_thresholds=custom_thresholds
    )

    ai_narrative = None
    if use_ai:
        ai_narrative = generate_ai_narrative(briefing)
        briefing["ai_narrative"] = ai_narrative

    existing_report = db.query(DailyReport).filter(DailyReport.report_date == report_date).first()
    if existing_report:
        report_obj = existing_report
        db.query(KpiResult).filter(KpiResult.report_id == report_obj.id).delete()
        db.query(AlertItem).filter(AlertItem.report_id == report_obj.id).delete()
        db.query(ActionItem).filter(ActionItem.report_id == report_obj.id).delete()
    else:
        report_obj = DailyReport(tenant_id=tenant.id, report_date=report_date)
        db.add(report_obj)

    report_obj.title = briefing["title"]
    report_obj.executive_summary = briefing["executive_summary"]
    report_obj.ai_narrative = ai_narrative
    report_obj.overall_attainment_pct = briefing["overall_attainment_pct"]
    report_obj.overall_scrap_pct = briefing["overall_scrap_pct"]
    report_obj.overall_downtime_pct = briefing["overall_downtime_pct"]
    report_obj.total_planned_qty = briefing["total_planned_qty"]
    report_obj.total_actual_qty = briefing["total_actual_qty"]
    report_obj.total_scrap_qty = briefing["total_scrap_qty"]
    report_obj.total_downtime_min = briefing["total_downtime_min"]
    report_obj.critical_alerts_count = briefing["critical_alerts_count"]
    report_obj.warning_alerts_count = briefing["warning_alerts_count"]
    report_obj.open_actions_count = briefing["open_actions_count"]

    report_obj.production_section = briefing["production_section"]
    report_obj.downtime_section = briefing["downtime_section"]
    report_obj.quality_section = briefing["quality_section"]
    report_obj.order_risk_section = briefing["order_risk_section"]
    report_obj.priorities_section = briefing["priorities_section"]
    report_obj.data_quality_notes = briefing["data_quality_notes"]

    db.commit()
    db.refresh(report_obj)

    for k in briefing["kpis"]:
        db.add(KpiResult(
            report_id=report_obj.id,
            metric_key=k["metric_key"],
            metric_name=k["metric_name"],
            category=k["category"],
            metric_value=k["metric_value"],
            target_value=k["target_value"],
            deviation_value=k["deviation_value"],
            unit=k["unit"],
            formula_repr=k["formula_repr"],
            data_adequacy=k["data_adequacy"]
        ))

    for a in briefing["alerts"]:
        db.add(AlertItem(
            report_id=report_obj.id,
            severity=a["severity"],
            category=a["category"],
            title=a["title"],
            message=a["message"],
            actual_value=a.get("actual_value"),
            threshold_value=a.get("threshold_value"),
            source_refs=a.get("source_refs", {})
        ))

    for act in briefing["priorities_section"]:
        db.add(ActionItem(
            report_id=report_obj.id,
            title=act["title"],
            description=act["description"],
            assigned_role=act["assigned_role"],
            priority=act["priority"],
            verification_method=act.get("verification_method")
        ))

    db.commit()

    briefing["id"] = report_obj.id
    briefing["machine_performances"] = briefing["production_section"].get("machines", [])
    briefing["shift_performances"] = briefing["production_section"].get("shifts", [])
    briefing["downtime_causes"] = briefing["downtime_section"].get("pareto_causes", [])
    briefing["order_risks"] = briefing["order_risk_section"].get("late_orders", []) + briefing["order_risk_section"].get("due_today_orders", [])
    briefing["priorities"] = briefing["priorities_section"]

    return briefing
