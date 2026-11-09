from typing import List, Dict, Any, Optional, Tuple
from backend.app.core.config import settings

def evaluate_deviations_and_actions(
    prod_summary: Dict[str, Any],
    downtime_summary: Dict[str, Any],
    order_summary: Dict[str, Any],
    data_quality: Dict[str, Any],
    custom_thresholds: Optional[Dict[str, float]] = None
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Tüm analitik verileri kurallardan geçirerek uyarıları (Alerts)
    ve somut aksiyon önerilerini (Actions) öncelik sırasına göre üretir.
    """
    thresh = {
        "min_attainment": settings.THRESHOLD_MIN_ATTAINMENT_PCT,
        "warning_attainment": settings.THRESHOLD_WARNING_ATTAINMENT_PCT,
        "max_scrap": settings.THRESHOLD_MAX_SCRAP_PCT,
        "warning_scrap": settings.THRESHOLD_WARNING_SCRAP_PCT,
        "max_unplanned_downtime": settings.THRESHOLD_MAX_UNPLANNED_DOWNTIME_MIN,
        "chronic_downtime_count": settings.THRESHOLD_CHRONIC_DOWNTIME_COUNT
    }
    if custom_thresholds:
        thresh.update(custom_thresholds)

    alerts: List[Dict[str, Any]] = []
    actions: List[Dict[str, Any]] = []

    # 1. KURAL: Üretim Hedefi Gerçekleşme Oranı Kontrolü
    att = prod_summary.get("overall_attainment_pct")
    if att is not None:
        if att < thresh["min_attainment"]:
            dev_qty = prod_summary.get("deviation_qty") or 0.0
            alerts.append({
                "severity": "CRITICAL",
                "category": "PRODUCTION",
                "title": f"Kritik Üretim Gerçekleşme Sapması (%{att})",
                "message": f"Dün planlanan üretime ulaşılamadı. Gerçekleşme %{att} seviyesinde kaldı (Sapma: {dev_qty:,.0f} adet eksik).",
                "actual_value": att,
                "threshold_value": thresh["min_attainment"],
                "source_refs": {"category": "Genel Üretim", "deviation_qty": dev_qty}
            })
            actions.append({
                "title": "Üretim Açığı ve Darboğaz İncelemesi",
                "description": f"En çok sapma yaşayan makineler ve vardiyalar için hat liderleriyle acil kök neden toplantısı yapılmalı.",
                "assigned_role": "Üretim Müdürü",
                "priority": "P1_URGENT",
                "verification_method": "Vardiya bazlı üretim logları ve operatör bildirimleri incelenecek."
            })
        elif att < thresh["warning_attainment"]:
            alerts.append({
                "severity": "WARNING",
                "category": "PRODUCTION",
                "title": f"Hedef Altı Üretim Uyarısı (%{att})",
                "message": f"Gerçekleşen üretim hedefin hafif altında kaldı (%{att}).",
                "actual_value": att,
                "threshold_value": thresh["warning_attainment"],
                "source_refs": {"category": "Genel Üretim"}
            })

    # Makine bazında kritik hedefin altında kalanlar
    for m in prod_summary.get("machines", []):
        m_att = m.get("attainment_pct")
        if m_att is not None and m_att < 75.0:
            m_code = m.get("machine_code")
            alerts.append({
                "severity": "CRITICAL",
                "category": "PRODUCTION",
                "title": f"Makine Hedef Altı: {m_code} (%{m_att})",
                "message": f"{m_code} tezgahında planlanan üretim hedefine ulaşılamadı (Gerçekleşme: %{m_att}).",
                "actual_value": m_att,
                "threshold_value": 75.0,
                "source_refs": {"machine_code": m_code}
            })

    # 2. KURAL: Fire ve Iskarta Oranı Kontrolü
    scr_pct = prod_summary.get("overall_scrap_pct")
    if scr_pct is not None:
        if scr_pct > thresh["max_scrap"]:
            scr_qty = prod_summary.get("total_scrap_qty") or 0.0
            alerts.append({
                "severity": "CRITICAL",
                "category": "QUALITY",
                "title": f"Yüksek Fire Oranı Uyarısı (%{scr_pct})",
                "message": f"Toplam fire oranı kritik eşik olan %{thresh['max_scrap']} değerini aştı (%{scr_pct}, Toplam: {scr_qty:,.0f} adet).",
                "actual_value": scr_pct,
                "threshold_value": thresh["max_scrap"],
                "source_refs": {"category": "Kalite", "scrap_qty": scr_qty}
            })
            top_scr_prod = prod_summary.get("top_scrap_products", [])
            scr_prod_hint = f"En çok fire veren ürün: {top_scr_prod[0]['product_code']} (%{top_scr_prod[0]['scrap_pct']})" if top_scr_prod else ""
            actions.append({
                "title": "Hammadde ve Kalıp Hassasiyeti Denetimi",
                "description": f"Aşırı fire veren hatlarda ilk ürün onayı, kalıp sıcaklığı ve hammadde lot numaraları kontrol edilmeli. {scr_prod_hint}",
                "assigned_role": "Kalite Kontrol Sorumlusu",
                "priority": "P1_URGENT",
                "verification_method": "Kalite kontrol formları ve ölçüm raporları doğrulanacak."
            })
        elif scr_pct > thresh["warning_scrap"]:
            alerts.append({
                "severity": "WARNING",
                "category": "QUALITY",
                "title": f"Fire Oranında Artış (%{scr_pct})",
                "message": f"Fire oranı tolerans sınırına yaklaştı (%{scr_pct}).",
                "actual_value": scr_pct,
                "threshold_value": thresh["warning_scrap"],
                "source_refs": {"category": "Kalite"}
            })

    # 3. KURAL: Plansız Duruş Süresi ve Kronik Arızalar
    unplanned_downtime = downtime_summary.get("unplanned_downtime_min") or 0.0
    if unplanned_downtime > thresh["max_unplanned_downtime"]:
        alerts.append({
            "severity": "CRITICAL",
            "category": "DOWNTIME",
            "title": f"Aşırı Plansız Duruş ({unplanned_downtime:.0f} dk)",
            "message": f"Dün fabrikada toplam {unplanned_downtime:.0f} dakika plansız arıza duruşu yaşandı.",
            "actual_value": unplanned_downtime,
            "threshold_value": thresh["max_unplanned_downtime"],
            "source_refs": {"category": "Duruş", "unplanned_min": unplanned_downtime}
        })
        pareto = downtime_summary.get("pareto_causes", [])
        top_reason = pareto[0]["reason"] if pareto else "Mekanik/Elektrik Arıza"
        actions.append({
            "title": "Arıza Kök Neden Analizi ve Yedek Parça İncelemesi",
            "description": f"En çok duruşa yol açan '{top_reason}' konusu için bakım ekibiyle arıza müdahale raporu hazırlanmalı.",
            "assigned_role": "Bakım Onarım Şefi",
            "priority": "P1_URGENT",
            "verification_method": "Bakım arıza kayıt formu ve parça değişim kaydı."
        })

    # Kronik Duruş Yaşayan Makineler (Günde 3+ duruş)
    for m in downtime_summary.get("top_downtime_machines", []):
        m_count = m.get("downtime_count", 0)
        m_code = m.get("machine_code")
        if m_count >= thresh["chronic_downtime_count"]:
            alerts.append({
                "severity": "WARNING",
                "category": "DOWNTIME",
                "title": f"Kronik Mikro Duruş: {m_code} ({m_count} Kez)",
                "message": f"{m_code} tezgahında gün içinde {m_count} farklı duruş kaydı oluştu (Toplam: {m['total_downtime_min']:.0f} dk).",
                "actual_value": float(m_count),
                "threshold_value": float(thresh["chronic_downtime_count"]),
                "source_refs": {"machine_code": m_code, "reasons": m.get("distinct_reasons", [])}
            })
            # Sadece bir kronik aksiyon ekle
            if not any(a["title"].startswith("Otonom Bakım") for a in actions):
                actions.append({
                    "title": f"Otonom Bakım ve Sensör Revizyonu ({m_code})",
                    "description": f"Sık duruş yaşayan {m_code} makinesinde sensör hassasiyeti, yağlama ve besleme kanalları vardiya başında kontrol edilmeli.",
                    "assigned_role": "Bakım Onarım Şefi",
                    "priority": "P2_HIGH",
                    "verification_method": "Sabah vardiyası otonom kontrol formu."
                })

    # 4. KURAL: Sipariş ve Sevkiyat Gecikmeleri
    late_orders = order_summary.get("late_orders", [])
    if late_orders:
        alerts.append({
            "severity": "CRITICAL",
            "category": "ORDER",
            "title": f"{len(late_orders)} Sipariş Vadesini Geçti!",
            "message": f"Müşteri termin tarihi geçmiş ancak sevkiyatı tamamlanmamış {len(late_orders)} sipariş bulunmaktadır.",
            "actual_value": float(len(late_orders)),
            "threshold_value": 0.0,
            "source_refs": {"late_orders_sample": [o["order_no"] for o in late_orders[:3]]}
        })
        actions.append({
            "title": "Müşteri Sevkiyat ve Termin Revizyonu",
            "description": f"Termini geçen siparişler için (başta {late_orders[0]['order_no']}) üretim tamamlama saati belirlenip müşteriye bilgi verilmeli.",
            "assigned_role": "Üretim Planlama Sorumlusu",
            "priority": "P1_URGENT",
            "verification_method": "Sipariş teslim taahhüt teyit formu."
        })

    due_today = order_summary.get("due_today_orders", [])
    if due_today:
        alerts.append({
            "severity": "WARNING",
            "category": "ORDER",
            "title": f"Bugün Teslim Edilecek {len(due_today)} Sipariş Var",
            "message": f"Bugün planlanan sevkiyatlar arasında {len(due_today)} sipariş bulunmaktadır.",
            "actual_value": float(len(due_today)),
            "threshold_value": 0.0,
            "source_refs": {"due_today_sample": [o["order_no"] for o in due_today[:3]]}
        })

    # 5. KURAL: Veri Kalitesi Uyarısı
    if data_quality.get("score_pct", 100) < 80:
        alerts.append({
            "severity": "INFO",
            "category": "DATA_QUALITY",
            "title": f"Veri Kalitesi Düşük (Skor: %{data_quality['score_pct']})",
            "message": "Bazı kayıtlarda planlanan adet veya arıza nedenleri eksik girilmiş.",
            "actual_value": float(data_quality["score_pct"]),
            "threshold_value": 80.0,
            "source_refs": {"notes": data_quality.get("notes", [])}
        })

    # 6. KURAL: Reçete ve Hammadde Sarfiyat Sapması
    for rv in prod_summary.get("recipe_variances", []):
        if rv.get("status") == "CRITICAL":
            p_code = rv.get("product_code", "")
            m_code = rv.get("machine_code", "")
            var_pct = rv.get("variance_pct", 0.0)
            alerts.append({
                "severity": "CRITICAL",
                "category": "RECIPE_VARIANCE",
                "title": f"Aşırı Reçete Sarfiyatı: {p_code} (+%{var_pct:.1f})",
                "message": f"{m_code} tezgahında standart reçete tüketimi %{var_pct:.1f} aşıldı. Hammadde israfı ve reçete sapması tespit edildi.",
                "actual_value": var_pct,
                "threshold_value": 10.0,
                "source_refs": {"product_code": p_code, "machine_code": m_code}
            })
            actions.append({
                "title": "Reçete Dozajlama ve Ekstrüzyon Kalibrasyonu",
                "description": f"{p_code} üretiminde reçete standartlarına dönülmesi için dozajlama terazisi ve hammadde besleme parametreleri denetlenmeli.",
                "assigned_role": "Üretim Mühendisi",
                "priority": "P1_URGENT",
                "verification_method": "Laboratuvar sarfiyat test raporu."
            })

    # 7. KURAL: Genel Ekipman Etkinliği (OEE) Kontrolü
    oee = prod_summary.get("overall_oee_pct")
    if oee is not None and oee < 70.0:
        alerts.append({
            "severity": "CRITICAL" if oee < 60.0 else "WARNING",
            "category": "OEE",
            "title": f"Düşük OEE Göstergesi (%{oee:.1f})",
            "message": f"Genel Ekipman Etkinliği %{oee:.1f} seviyesinde kaldı (Dünya standardı hedefi: %85.0).",
            "actual_value": oee,
            "threshold_value": 70.0,
            "source_refs": {
                "availability": prod_summary.get("overall_availability_pct"),
                "performance": prod_summary.get("overall_performance_pct"),
                "quality": prod_summary.get("overall_quality_pct")
            }
        })

    # Öncelik sıralaması: P1_URGENT en üstte, en fazla 5 aksiyon
    priority_weights = {"P1_URGENT": 1, "P2_HIGH": 2, "P3_NORMAL": 3}
    actions.sort(key=lambda x: priority_weights.get(x["priority"], 99))
    top_actions = actions[:5]

    return alerts, top_actions
