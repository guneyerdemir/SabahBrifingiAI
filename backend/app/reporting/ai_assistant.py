"""
Sabah Brifingi AI — Yönetici Doğal Dil Yorumlama Asistanı
Doğrulanmış deterministik KPI ve sapma verilerini profesyonel bir fabrika genel müdürü diliyle özetler.
Desteklenen Motorlar:
1. INTERNAL (Dahili Deterministik Zekâ Motoru - Sıfır Kurulum / %100 Offline)
2. OPENAI (GPT-4o / GPT-4o-mini)
3. OLLAMA (Yerel Açık Kaynak LLM - Llama 3 / Mistral / Qwen)
"""
import os
from typing import Dict, Any, Optional
import httpx
from backend.app.core.config import settings


def generate_internal_nlg_narrative(briefing_summary: Dict[str, Any]) -> str:
    """
    Harici bir LLM bağlantısı olmadan, kural tabanlı doğal dil üretim (NLG)
    motoru ile profesyonel bir sabah brifingi yönetici değerlendirmesi üretir.
    """
    rep_date = briefing_summary.get("report_date", "")
    p_qty = briefing_summary.get("total_planned_qty") or 0.0
    a_qty = briefing_summary.get("total_actual_qty") or 0.0
    att = briefing_summary.get("overall_attainment_pct")
    scr_pct = briefing_summary.get("overall_scrap_pct")
    scr_qty = briefing_summary.get("total_scrap_qty") or 0.0
    down_min = briefing_summary.get("total_downtime_min") or 0.0
    
    pareto_causes = briefing_summary.get("downtime_section", {}).get("pareto_causes", [])
    top_cause = pareto_causes[0]["reason"] if pareto_causes else None
    top_cause_dur = pareto_causes[0]["total_duration_min"] if pareto_causes else 0.0

    priorities = briefing_summary.get("priorities_section", [])
    top_priorities = [p.get("title") for p in priorities[:2]]

    order_risks = briefing_summary.get("order_risk_section", {}).get("late_orders", [])
    otif = briefing_summary.get("order_risk_section", {}).get("otif_pct")

    # Paragraf 1: Üretim ve Hacim Değerlendirmesi
    p1 = ""
    if att is not None and p_qty > 0:
        if att >= 95.0:
            p1 = (
                f"Dünkü üretim operasyonları, planlanan {p_qty:,.0f} adede karşılık {a_qty:,.0f} adet ile "
                f"%{att:.1f} gerçekleşme oranına ulaşmış ve genel bütçe hedefleriyle tam uyum sağlamıştır. "
                f"Vardiyalar arası denge korunmuş olup hat kapasite kullanımı verimli bir seyir izlemiştir."
            )
        elif att >= 85.0:
            p1 = (
                f"Dünkü üretim hacmi planlanan {p_qty:,.0f} adedin gerisinde kalarak {a_qty:,.0f} adet "
                f"(%{att:.1f} gerçekleşme) seviyesinde tamamlanmıştır. Oluşan {(p_qty - a_qty):,.0f} adetlik sapma, "
                f"haftalık sipariş termin takvimini riske atmamak adına bugünkü ek vardiya planlamasıyla telafi edilmelidir."
            )
        else:
            p1 = (
                f"Dünkü vardiyalarda ciddi bir üretim darboğazı yaşanmış; planlanan {p_qty:,.0f} adede karşılık "
                f"yalnızca {a_qty:,.0f} adet üretilebilmiştir (Gerçekleşme: %{att:.1f}). Toplam {(p_qty - a_qty):,.0f} adetlik "
                f"üretim açığı acil operasyonel müdahale gerektirmektedir."
            )
    else:
        p1 = f"Dün fabrikada toplam {a_qty:,.0f} adet üretim kaydı işlenmiştir."

    # Paragraf 2: Duruş ve Kalite Teşhisi
    p2_parts = []
    if down_min > 0:
        if top_cause:
            p2_parts.append(
                f"Toplam {down_min:.0f} dakikalık plansız duruş kaydedilmiş olup, arıza Pareto analizinde en büyük kayba "
                f"'{top_cause}' ({top_cause_dur:.0f} dk) neden olmuştur."
            )
        else:
            p2_parts.append(f"Toplam {down_min:.0f} dakikalık duruş süresi operasyonel akışı yavaşlatmıştır.")
            
    if scr_pct is not None:
        if scr_pct > 3.0:
            p2_parts.append(
                f"Kalite göstergelerinde fire oranı %{scr_pct:.1f} ile kritik eşiğin üzerine çıkmış, "
                f"toplam {scr_qty:,.0f} adet ürün ıskartaya ayrılmıştır. Kalıp ve hammadde parametrelerinin ivedilikle denetlenmesi şarttır."
            )
        else:
            p2_parts.append(
                f"Fire oranı %{scr_pct:.1f} ({scr_qty:,.0f} adet) seviyesinde kalarak kalite tolerans sınırları içinde kontrol altında tutulmuştur."
            )
    p2 = " ".join(p2_parts)

    # Paragraf 3: Sevkiyat ve Yönetici Aksiyon Direktifi
    p3_parts = []
    if order_risks:
        p3_parts.append(
            f"Müşteri teslimatlarında {len(order_risks)} adet siparişte termin gecikme riski bulunmaktadır (OTIF: %{otif or 0:.1f})."
        )
    if top_priorities:
        p3_parts.append(
            f"Bugünkü sabah koordinasyon toplantısında öncelikle '{top_priorities[0]}' konusuna odaklanılması "
            f"ve ilgili bölüm şeflerinin sahada aksiyon doğrulamasını tamamlaması önerilmektedir."
        )
    else:
        p3_parts.append("Operasyonel sürekliliğin korunması için standart bakım ve kalite kontrollerine devam edilmelidir.")
    p3 = " ".join(p3_parts)

    return f"{p1}\n\n{p2}\n\n{p3}"


def generate_ai_narrative(
    briefing_summary: Dict[str, Any],
    ai_provider: Optional[str] = None,
    api_key_override: Optional[str] = None,
    model_override: Optional[str] = None,
    local_url_override: Optional[str] = None,
) -> Optional[str]:
    """
    Doğrulanmış deterministik KPI sonuçlarını ve sapmaları profesyonel
    bir fabrika genel müdürü diliyle doğal dilde özetler.
    
    Yapay zekâ kesinlikle yeni sayı veya kök neden uydurmaz.
    Harici servis yoksa veya hata verirse dahili akıllı NLG motoruna yumuşak geçiş (fallback) yapar.
    """
    provider = (ai_provider or getattr(settings, "AI_PROVIDER", "INTERNAL")).upper()
    api_key = api_key_override or settings.OPENAI_API_KEY or os.environ.get("OPENAI_API_KEY")
    local_url = local_url_override or settings.LOCAL_LLM_URL
    model_name = model_override or settings.OPENAI_MODEL

    # Eğer harici LLM (OpenAI veya Ollama) isteniyorsa:
    if provider in ("OPENAI", "OLLAMA") or (api_key or local_url):
        payload_data = {
            "report_date": briefing_summary.get("report_date"),
            "total_planned": briefing_summary.get("total_planned_qty"),
            "total_actual": briefing_summary.get("total_actual_qty"),
            "attainment_pct": briefing_summary.get("overall_attainment_pct"),
            "scrap_pct": briefing_summary.get("overall_scrap_pct"),
            "total_downtime_min": briefing_summary.get("total_downtime_min"),
            "top_downtime_causes": [c["reason"] for c in briefing_summary.get("downtime_section", {}).get("pareto_causes", [])[:3]],
            "critical_alerts": [a["title"] for a in briefing_summary.get("alerts", []) if a.get("severity") == "CRITICAL"],
            "top_priorities": [p["title"] for p in briefing_summary.get("priorities_section", [])[:3]]
        }
        
        system_prompt = (
            "Sen deneyimli bir yalın üretim danışmanı ve fabrika yönetim asistanısın. "
            "Sana sağlanan sayısal KPI verilerini kullanarak fabrika genel müdürüne 3 paragraflık, "
            "net, aksiyon odaklı, saygılı ve profesyonel bir sabah brifingi metni yaz. "
            "KESİN KURALLAR: "
            "1. Verilen sayılar haricinde asla sayı uydurma. "
            "2. Veride olmayan bir arıza nedeni veya kök neden iddia etme. "
            "3. Doğrudan aksiyona ve bugün öncelik verilmesi gereken operasyonel konulara odaklan."
        )
        
        user_prompt = f"Dünkü Üretim Göstergeleri Özeti: {payload_data}"

        try:
            target_url = local_url or "https://api.openai.com/v1/chat/completions"
            if not target_url.endswith("/chat/completions"):
                target_url = target_url.rstrip("/") + "/chat/completions"

            headers = {
                "Content-Type": "application/json"
            }
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            else:
                headers["Authorization"] = "Bearer ollama"

            body = {
                "model": model_name or ("llama3" if "localhost" in target_url else "gpt-4o-mini"),
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                "temperature": 0.3,
                "max_tokens": 500
            }

            with httpx.Client(timeout=12.0) as client:
                resp = client.post(target_url, headers=headers, json=body)
                if resp.status_code == 200:
                    data = resp.json()
                    content = data["choices"][0]["message"]["content"].strip()
                    if content:
                        return content
        except Exception as e:
            # LLM bağlantı hatası durumunda sessizce dahili NLG motoruna dön
            pass

    # Varsayılan ve garantili motor: Dahili Deterministik Doğal Dil Motoru
    return generate_internal_nlg_narrative(briefing_summary)
