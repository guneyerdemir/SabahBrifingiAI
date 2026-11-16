from typing import List, Dict, Any, Optional, Tuple, Union
from decimal import Decimal
from datetime import date, timedelta
from collections import defaultdict


def _safe_float(val: Any) -> Optional[float]:
    """Float, Decimal veya string sayıları güvenle float'a dönüştürür."""
    if val is None:
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def calculate_attainment(planned_qty: Any, actual_qty: Any) -> Optional[float]:
    """
    Üretim hedefi gerçekleşme oranını hesaplar.
    Planlanan üretim sıfır, negatif veya tanımsız ise oran hesaplanamaz (None döner).
    """
    p = _safe_float(planned_qty)
    a = _safe_float(actual_qty)
    if p is None or p <= 0 or a is None:
        return None
    return round((a / p) * 100.0, 2)


def calculate_deviation(planned_qty: Any, actual_qty: Any) -> Tuple[Optional[float], Optional[float]]:
    """
    Üretim hedefi sapmasını hem mutlak adet hem de yüzdesel olarak döner: (adet_farkı, yuzde_fark)
    """
    p = _safe_float(planned_qty)
    a = _safe_float(actual_qty)
    if p is None or a is None:
        return (None, None)
    diff = round(a - p, 2)
    pct = round((diff / p) * 100.0, 2) if p > 0 else None
    return (diff, pct)


def calculate_scrap_rate(scrap_qty: Any, total_produced_qty: Any) -> Optional[float]:
    """
    Fire / Iskarta oranını hesaplar.
    Formül: (Fire Adedi / Toplam Üretilen Adet) * 100
    Toplam üretim sıfır veya tanımsız ise None döner.
    """
    s = _safe_float(scrap_qty)
    t = _safe_float(total_produced_qty)
    if t is None or t <= 0 or s is None:
        return None
    return round((s / t) * 100.0, 2)


def calculate_downtime_rate(downtime_min: Any, planned_runtime_min: Any) -> Optional[float]:
    """
    Duruş oranını hesaplar: (Duruş Süresi / Planlanan Çalışma Süresi) * 100
    """
    d = _safe_float(downtime_min) or 0.0
    p = _safe_float(planned_runtime_min)
    if p is None or p <= 0:
        return None
    return round((d / p) * 100.0, 2)


def calculate_otif(delivered_in_full_count: int, total_due_count: int) -> Optional[float]:
    """
    Zamanında ve eksiksiz sevkiyat oranını (OTIF %) hesaplar.
    """
    if total_due_count <= 0:
        return None
    return round((delivered_in_full_count / total_due_count) * 100.0, 2)


def calculate_oee(
    planned_runtime_min: Any,
    downtime_min: Any,
    planned_qty: Any,
    actual_qty: Any,
    good_qty: Any = None,
    scrap_qty: Any = None
) -> Dict[str, Optional[float]]:
    """
    Genel Ekipman Etkinliği (OEE) ve üç temel bileşenini deterministik olarak hesaplar:
    1. Kullanılabilirlik (Availability %) = (Çalışma Süresi / Planlanan Çalışma Süresi) * 100
    2. Performans (Performance %) = (Fiili Üretim / Planlanan Üretim) * 100
    3. Kalite (Quality %) = (Sağlam Mamul / Fiili Üretim) * 100
    OEE % = (Availability * Performance * Quality) / 10000
    """
    prt = _safe_float(planned_runtime_min)
    dt = _safe_float(downtime_min) or 0.0
    pq = _safe_float(planned_qty)
    aq = _safe_float(actual_qty)
    gq = _safe_float(good_qty)
    sq = _safe_float(scrap_qty)

    if not prt or prt <= 0:
        availability_pct = None
    else:
        operating_time = max(0.0, prt - dt)
        availability_pct = round((operating_time / prt) * 100.0, 2)

    if not pq or pq <= 0 or aq is None:
        performance_pct = None
    else:
        performance_pct = round((aq / pq) * 100.0, 2)

    if not aq or aq <= 0:
        quality_pct = None
    else:
        actual_good = gq if gq is not None else (aq - (sq or 0.0))
        actual_good = max(0.0, actual_good)
        quality_pct = round((actual_good / aq) * 100.0, 2)

    if availability_pct is not None and performance_pct is not None and quality_pct is not None:
        effective_perf = min(performance_pct, 120.0)
        oee_val = (availability_pct / 100.0) * (effective_perf / 100.0) * (quality_pct / 100.0) * 100.0
        oee_pct = round(oee_val, 2)
    else:
        oee_pct = None

    return {
        "availability_pct": availability_pct,
        "performance_pct": performance_pct,
        "quality_pct": quality_pct,
        "oee_pct": oee_pct
    }


def calculate_recipe_variance(
    standard_qty_per_unit: Any,
    actual_qty_per_unit: Any,
    total_produced_qty: Any = None
) -> Dict[str, Any]:
    """
    Reçete ve standart sarfiyat sapma analizini gerçekleştirir.
    Formül: ((Fiili Sarfiyat - Standart Sarfiyat) / Standart Sarfiyat) * 100
    """
    std = _safe_float(standard_qty_per_unit)
    act = _safe_float(actual_qty_per_unit)
    tot = _safe_float(total_produced_qty)

    if std is None or std <= 0 or act is None:
        return {
            "standard_per_unit": std,
            "actual_per_unit": act,
            "variance_per_unit": None,
            "variance_pct": None,
            "total_excess_qty": None,
            "status": "NORMAL"
        }

    diff = round(act - std, 4)
    pct = round((diff / std) * 100.0, 2)
    total_excess = round(diff * (tot or 1.0), 2) if tot else None

    if pct > 10.0:
        status = "CRITICAL"
    elif pct > 4.0:
        status = "WARNING"
    elif pct < -2.0:
        status = "SAVING"
    else:
        status = "NORMAL"

    return {
        "standard_per_unit": std,
        "actual_per_unit": act,
        "variance_per_unit": diff,
        "variance_pct": pct,
        "total_excess_qty": total_excess,
        "status": status
    }


def aggregate_production_metrics(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Üretim kayıtlarından fabrika, makine ve vardiya düzeyinde KPI özetlerini çıkarır.
    """
    total_planned = 0.0
    total_actual = 0.0
    total_scrap = 0.0
    total_good = 0.0
    total_planned_runtime = 0.0
    total_actual_runtime = 0.0
    
    has_planned = False
    has_actual = False
    has_scrap = False
    
    # Makine ve Vardiya bazında toplamlar
    by_machine = defaultdict(lambda: {
        "planned_qty": 0.0, "actual_qty": 0.0, "scrap_qty": 0.0, "good_qty": 0.0,
        "has_planned": False, "has_actual": False, "has_scrap": False, "downtime_min": 0.0,
        "planned_runtime_min": 0.0, "actual_runtime_min": 0.0
    })
    
    by_shift = defaultdict(lambda: {
        "planned_qty": 0.0, "actual_qty": 0.0, "scrap_qty": 0.0, "good_qty": 0.0,
        "has_planned": False, "has_actual": False, "has_scrap": False
    })
    
    by_product = defaultdict(lambda: {
        "product_name": "", "planned_qty": 0.0, "actual_qty": 0.0, "scrap_qty": 0.0
    })
    
    for r in records:
        mach = r.get("machine_code") or "GENEL"
        shf = r.get("shift") or "Vardiya 1"
        p_code = r.get("product_code") or "TANIMSIZ"
        p_name = r.get("product_name") or p_code
        
        p_qty = _safe_float(r.get("planned_qty"))
        a_qty = _safe_float(r.get("actual_qty"))
        s_qty = _safe_float(r.get("scrap_qty"))
        g_qty = _safe_float(r.get("good_qty"))
        
        if p_qty is not None:
            total_planned += p_qty
            by_machine[mach]["planned_qty"] += p_qty
            by_machine[mach]["has_planned"] = True
            by_shift[shf]["planned_qty"] += p_qty
            by_shift[shf]["has_planned"] = True
            by_product[p_code]["planned_qty"] += p_qty
            has_planned = True
            
        if a_qty is not None:
            total_actual += a_qty
            by_machine[mach]["actual_qty"] += a_qty
            by_machine[mach]["has_actual"] = True
            by_shift[shf]["actual_qty"] += a_qty
            by_shift[shf]["has_actual"] = True
            by_product[p_code]["actual_qty"] += a_qty
            has_actual = True
            
        if s_qty is not None:
            total_scrap += s_qty
            by_machine[mach]["scrap_qty"] += s_qty
            by_machine[mach]["has_scrap"] = True
            by_shift[shf]["scrap_qty"] += s_qty
            by_shift[shf]["has_scrap"] = True
            by_product[p_code]["scrap_qty"] += s_qty
            has_scrap = True
            
        if g_qty is not None:
            total_good += g_qty
            by_machine[mach]["good_qty"] += g_qty
            by_shift[shf]["good_qty"] += g_qty
            
        prt = _safe_float(r.get("planned_runtime_min"))
        if prt is not None:
            total_planned_runtime += prt
            by_machine[mach]["planned_runtime_min"] += prt
        art = _safe_float(r.get("actual_runtime_min"))
        if art is not None:
            total_actual_runtime += art
            by_machine[mach]["actual_runtime_min"] += art
            
        by_product[p_code]["product_name"] = p_name

    # Reçete ve sarfiyat sapma tespiti
    recipe_variances = []
    for r in records:
        extra = r.get("raw_extra") or {}
        std_c = extra.get("standard_consumption_per_unit") or extra.get("standard_milk_per_kg")
        act_c = extra.get("actual_consumption_per_unit") or extra.get("actual_milk_per_kg")
        if std_c is not None and act_c is not None:
            rv = calculate_recipe_variance(float(std_c), float(act_c), r.get("actual_qty"))
            rv["machine_code"] = r.get("machine_code")
            rv["product_code"] = r.get("product_code")
            recipe_variances.append(rv)

    # Genel fabrika oranları
    overall_attainment = calculate_attainment(total_planned if has_planned else None, total_actual if has_actual else None)
    overall_scrap_pct = calculate_scrap_rate(total_scrap if has_scrap else None, total_actual if has_actual else None)
    att_diff_qty, att_diff_pct = calculate_deviation(total_planned if has_planned else None, total_actual if has_actual else None)

    # Genel Fabrika OEE'si
    overall_oee_res = calculate_oee(
        total_planned_runtime if total_planned_runtime > 0 else None,
        None,
        total_planned if has_planned else None,
        total_actual if has_actual else None,
        total_good if total_good > 0 else None,
        total_scrap if has_scrap else None
    )
    
    # Makine listesi çıktısı
    machines_summary = []
    for mach, mdata in by_machine.items():
        m_planned = mdata["planned_qty"] if mdata["has_planned"] else None
        m_actual = mdata["actual_qty"] if mdata["has_actual"] else None
        m_scrap = mdata["scrap_qty"] if mdata["has_scrap"] else None
        m_good = mdata["good_qty"] if mdata["good_qty"] > 0 else None
        m_prt = mdata["planned_runtime_min"] if mdata["planned_runtime_min"] > 0 else None
        
        m_att = calculate_attainment(m_planned, m_actual)
        m_scr_pct = calculate_scrap_rate(m_scrap, m_actual)
        m_oee = calculate_oee(m_prt, mdata["downtime_min"], m_planned, m_actual, m_good, m_scrap)
        
        status = "NORMAL"
        if m_att is not None and m_att < 85.0:
            status = "CRITICAL"
        elif (m_att is not None and m_att < 92.0) or (m_scr_pct is not None and m_scr_pct > 3.5):
            status = "WARNING"
            
        machines_summary.append({
            "machine_code": mach,
            "planned_qty": m_planned,
            "actual_qty": m_actual,
            "attainment_pct": m_att,
            "scrap_qty": m_scrap,
            "scrap_pct": m_scr_pct,
            "downtime_min": mdata["downtime_min"],
            "oee_pct": m_oee["oee_pct"],
            "availability_pct": m_oee["availability_pct"],
            "performance_pct": m_oee["performance_pct"],
            "quality_pct": m_oee["quality_pct"],
            "status": status
        })
    
    # Vardiya listesi çıktısı
    shifts_summary = []
    for shf, sdata in by_shift.items():
        s_planned = sdata["planned_qty"] if sdata["has_planned"] else None
        s_actual = sdata["actual_qty"] if sdata["has_actual"] else None
        s_scrap = sdata["scrap_qty"] if sdata["has_scrap"] else None
        
        shifts_summary.append({
            "shift": shf,
            "planned_qty": s_planned,
            "actual_qty": s_actual,
            "attainment_pct": calculate_attainment(s_planned, s_actual),
            "scrap_qty": s_scrap,
            "scrap_pct": calculate_scrap_rate(s_scrap, s_actual)
        })

    # Ürün bazlı fire sıralaması
    products_scrap_sorted = []
    for p_code, pdata in by_product.items():
        p_act = pdata["actual_qty"]
        p_scr = pdata["scrap_qty"]
        scr_rate = calculate_scrap_rate(p_scr, p_act)
        products_scrap_sorted.append({
            "product_code": p_code,
            "product_name": pdata["product_name"],
            "actual_qty": p_act,
            "scrap_qty": p_scr,
            "scrap_pct": scr_rate
        })
    products_scrap_sorted.sort(key=lambda x: (x["scrap_pct"] or 0.0), reverse=True)

    return {
        "total_planned_qty": round(total_planned, 2) if has_planned else None,
        "total_actual_qty": round(total_actual, 2) if has_actual else None,
        "total_scrap_qty": round(total_scrap, 2) if has_scrap else None,
        "total_good_qty": round(total_good, 2) if total_good > 0 else (round(total_actual - total_scrap, 2) if has_actual and has_scrap else None),
        "overall_attainment_pct": overall_attainment,
        "overall_scrap_pct": overall_scrap_pct,
        "overall_oee_pct": overall_oee_res["oee_pct"],
        "overall_availability_pct": overall_oee_res["availability_pct"],
        "overall_performance_pct": overall_oee_res["performance_pct"],
        "overall_quality_pct": overall_oee_res["quality_pct"],
        "deviation_qty": att_diff_qty,
        "deviation_pct": att_diff_pct,
        "planned_runtime_min": total_planned_runtime if total_planned_runtime > 0 else None,
        "actual_runtime_min": total_actual_runtime if total_actual_runtime > 0 else None,
        "machines": sorted(machines_summary, key=lambda x: (x["attainment_pct"] is None, x["attainment_pct"] or 0)),
        "shifts": sorted(shifts_summary, key=lambda x: x["shift"]),
        "top_scrap_products": products_scrap_sorted[:5],
        "recipe_variances": recipe_variances
    }


def aggregate_downtime_metrics(downtime_records: List[Dict[str, Any]], planned_runtime_min: Optional[float] = None) -> Dict[str, Any]:
    """
    Duruş kayıtlarından toplam duruş sürelerini, Pareto nedenlerini ve makine kırılımlarını çıkarır.
    """
    total_downtime_min = 0.0
    by_category = defaultdict(float)
    by_reason = defaultdict(lambda: {"duration_min": 0.0, "count": 0, "category": "UNPLANNED"})
    by_machine = defaultdict(lambda: {"duration_min": 0.0, "count": 0, "reasons": set()})
    
    for d in downtime_records:
        dur = float(d.get("duration_min") or 0.0)
        cat = str(d.get("category") or "UNPLANNED").upper()
        rsn = str(d.get("reason") or "Belirtilmemiş Duruş").strip()
        mach = str(d.get("machine_code") or "GENEL").strip()
        
        total_downtime_min += dur
        by_category[cat] += dur
        
        by_reason[rsn]["duration_min"] += dur
        by_reason[rsn]["count"] += 1
        by_reason[rsn]["category"] = cat
        
        by_machine[mach]["duration_min"] += dur
        by_machine[mach]["count"] += 1
        by_machine[mach]["reasons"].add(rsn)
        
    # Pareto analizi: Süreye göre azalan sıralama
    pareto_reasons = []
    for rsn, rdata in by_reason.items():
        dur = rdata["duration_min"]
        pct = round((dur / total_downtime_min * 100.0), 1) if total_downtime_min > 0 else 0.0
        pareto_reasons.append({
            "reason": rsn,
            "category": rdata["category"],
            "total_duration_min": round(dur, 1),
            "percentage_of_total": pct,
            "frequency": rdata["count"]
        })
    pareto_reasons.sort(key=lambda x: x["total_duration_min"], reverse=True)
    
    # Makine duruş sıralaması
    machines_downtime = []
    for mach, mdata in by_machine.items():
        machines_downtime.append({
            "machine_code": mach,
            "total_downtime_min": round(mdata["duration_min"], 1),
            "downtime_count": mdata["count"],
            "distinct_reasons": list(mdata["reasons"])
        })
    machines_downtime.sort(key=lambda x: x["total_downtime_min"], reverse=True)

    downtime_rate = calculate_downtime_rate(total_downtime_min, planned_runtime_min)

    return {
        "total_downtime_min": round(total_downtime_min, 1),
        "downtime_rate_pct": downtime_rate,
        "by_category": {k: round(v, 1) for k, v in by_category.items()},
        "unplanned_downtime_min": round(by_category.get("UNPLANNED", 0.0), 1),
        "pareto_causes": pareto_reasons,
        "top_downtime_machines": machines_downtime
    }


def aggregate_order_metrics(order_records: List[Dict[str, Any]], reference_date: Optional[date] = None) -> Dict[str, Any]:
    """
    Sipariş ve sevkiyat kayıtlarını değerlendirir. Geciken ve riskli siparişleri tespit eder.
    """
    if reference_date is None:
        reference_date = date.today()
        
    total_orders = len(order_records)
    delivered_on_time_in_full = 0
    total_due_orders = 0
    
    late_orders = []
    due_today_orders = []
    upcoming_orders = []
    
    for ord_rec in order_records:
        p_date = ord_rec.get("planned_delivery_date")
        o_qty = float(ord_rec.get("order_qty") or 0.0)
        d_qty = float(ord_rec.get("delivered_qty") or 0.0)
        status = ord_rec.get("status") or "PENDING"
        order_no = ord_rec.get("order_no") or "TANIMSIZ"
        customer = ord_rec.get("customer_name") or "İsimsiz Müşteri"
        p_code = ord_rec.get("product_code") or ""
        
        if p_date is None:
            continue
            
        is_due = (p_date < reference_date)
        if is_due:
            total_due_orders += 1
            if d_qty >= o_qty:
                delivered_on_time_in_full += 1
                
        # Gecikme kontrolü
        if p_date < reference_date and d_qty < o_qty:
            delay_days = (reference_date - p_date).days
            late_orders.append({
                "order_no": order_no,
                "customer_name": customer,
                "product_code": p_code,
                "order_qty": o_qty,
                "delivered_qty": d_qty,
                "planned_delivery_date": str(p_date),
                "delay_days": delay_days,
                "risk_level": "CRITICAL",
                "risk_reason": f"Teslim tarihi {delay_days} gün geçti. Kalan miktar: {round(o_qty - d_qty, 1)}"
            })
        elif p_date == reference_date and d_qty < o_qty:
            due_today_orders.append({
                "order_no": order_no,
                "customer_name": customer,
                "product_code": p_code,
                "order_qty": o_qty,
                "delivered_qty": d_qty,
                "planned_delivery_date": str(p_date),
                "delay_days": 0,
                "risk_level": "WARNING",
                "risk_reason": f"Bugün sevk edilmesi gerekiyor. Sevk oranı: %{round((d_qty/o_qty*100),1) if o_qty > 0 else 0}"
            })
        elif reference_date < p_date <= reference_date + timedelta(days=2) and d_qty < o_qty:
            upcoming_orders.append({
                "order_no": order_no,
                "customer_name": customer,
                "product_code": p_code,
                "order_qty": o_qty,
                "delivered_qty": d_qty,
                "planned_delivery_date": str(p_date),
                "delay_days": -(p_date - reference_date).days,
                "risk_level": "INFO",
                "risk_reason": f"Yaklaşan termin ({(p_date - reference_date).days} gün kaldı)."
            })
            
    otif_pct = calculate_otif(delivered_on_time_in_full, total_due_orders)
    
    # Risk sıralaması
    late_orders.sort(key=lambda x: x["delay_days"], reverse=True)
    
    return {
        "total_orders": total_orders,
        "total_due_orders": total_due_orders,
        "otif_pct": otif_pct,
        "late_orders_count": len(late_orders),
        "due_today_count": len(due_today_orders),
        "late_orders": late_orders,
        "due_today_orders": due_today_orders,
        "upcoming_orders": upcoming_orders
    }


def evaluate_data_quality(prod_records: List[Dict[str, Any]], downtime_records: List[Dict[str, Any]], order_records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Yüklenen verilerin tamlık, tutarlılık ve güvenilirlik puanını çıkarır.
    """
    total_records = len(prod_records) + len(downtime_records) + len(order_records)
    if total_records == 0:
        return {"score_pct": 0, "status": "NO_DATA", "notes": ["İşlenecek kayıt bulunamadı."]}
        
    issues = []
    missing_planned_count = sum(1 for r in prod_records if r.get("planned_qty") is None)
    unassigned_downtime_count = sum(1 for d in downtime_records if d.get("reason") in ["Belirtilmemiş Duruş", None, ""])
    missing_order_due_date = sum(1 for o in order_records if o.get("planned_delivery_date") is None)
    
    if missing_planned_count > 0:
        issues.append(f"{missing_planned_count} üretim satırında planlanan adet eksik (hedef gerçekleşme hesaplanamadı).")
    if unassigned_downtime_count > 0:
        issues.append(f"{unassigned_downtime_count} duruş kaydında arıza nedeni belirtilmemiş.")
    if missing_order_due_date > 0:
        issues.append(f"{missing_order_due_date} sipariş satırında termin tarihi eksik.")
        
    penalty = (missing_planned_count * 2) + (unassigned_downtime_count * 3) + (missing_order_due_date * 5)
    score = max(20, min(100, 100 - int(penalty)))
    
    return {
        "score_pct": score,
        "status": "EXCELLENT" if score >= 90 else ("GOOD" if score >= 75 else "NEEDS_IMPROVEMENT"),
        "notes": issues if issues else ["Tüm kritik alanlar eksiksiz ve doğrulanmış."]
    }
