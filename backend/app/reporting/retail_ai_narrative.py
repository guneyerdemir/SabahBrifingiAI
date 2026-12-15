"""
SabahBrifingiAI Retail Edition — Çok Sağlayıcılı AI Yönetici Yorumlama Motoru
Doğrulanmış deterministik perakende verilerini profesyonel bir perakende genel müdürü diliyle özetler.
Motorlar:
1. INTERNAL: %100 Çevrimdışı, deterministik şablon motoru (Sıfır Halüsinasyon).
2. OPENAI: GPT-4o / GPT-4o-mini entegrasyonu.
3. OLLAMA: Yerel LLM entegrasyonu.
"""

from typing import Dict, Any, Optional
from decimal import Decimal
import httpx

from backend.app.core.config import settings


def generate_internal_retail_nlg(briefing: Dict[str, Any]) -> str:
    """Dahili deterministik zekâ motoru ile profesyonel Türkçe yönetici brifingi üretir."""
    rep_date = briefing.get("report_date", "")
    chain = briefing.get("chain_summary", {})
    missing = briefing.get("missing_branches", [])
    branches = briefing.get("branches", [])
    skt_alerts = briefing.get("skt_alerts", [])
    actions = briefing.get("prioritized_actions", [])

    gross = chain.get("gross_turnover", Decimal("0.00"))
    net = chain.get("net_sales_ex_vat", Decimal("0.00"))
    sales_profit = chain.get("sales_gross_profit", Decimal("0.00"))
    sales_margin = chain.get("sales_gross_margin_pct", Decimal("0.00"))
    spoilage = chain.get("direct_spoilage_cost", Decimal("0.00"))
    spoilage_rate = chain.get("direct_spoilage_rate_pct", Decimal("0.00"))
    op_profit = chain.get("operational_gross_profit", Decimal("0.00"))
    op_margin = chain.get("operational_gross_margin_pct", Decimal("0.00"))
    receipts = chain.get("receipt_count", 0)
    avg_basket = chain.get("average_basket_size", Decimal("0.00"))

    paragraphs = []

    # Veri Bütünlüğü Uyarısı (Eksik Veri Varsa En Üstte)
    if missing:
        missing_names = ", ".join([m["branch_name"] for m in missing])
        paragraphs.append(
            f"⚠️ DİKKAT (VERİ AKIŞI KESİNTİSİ): {rep_date} tarihli sabah brifingi, "
            f"{missing_names} şubelerinin veri iletimi geciktiği için eksik şubeler hariç tutularak derlenmiştir. "
            f"Aşağıdaki finansal göstergeler yalnızca verisi tam olan {len(branches)} şubenin fiili hareketlerini yansıtmaktadır."
        )

    # Paragraf 1: Ciro ve Satış Hacmi
    p1 = (
        f"{rep_date} tarihinde zincir genelinde toplam {receipts:,} adet satış belgesi / işlem kaydı işlenmiş, "
        f"KDV dahil {gross:,.2f} TL (KDV hariç net {net:,.2f} TL) ciro elde edilmiştir. "
        f"Ortalama işlem tutarı {avg_basket:,.2f} TL olarak gerçekleşmiştir. "
        f"Satılan malın maliyeti düşüldüğünde Satış Brüt Kârı {sales_profit:,.2f} TL "
        f"(%{sales_margin:.2f} kâr marjı) seviyesindedir."
    )
    paragraphs.append(p1)

    # Paragraf 2: Çift Kârlılık ve Tezgâh Zayiatı Teşhisi
    p2 = (
        f"Operasyonel kârlılık merceğinde incelendiğinde; gün içinde reyonlarda toplam {spoilage:,.2f} TL "
        f"doğrudan fire ve zayiat (%{spoilage_rate:.2f} fire oranı) kaydedilmiştir. "
        f"Doğrudan fire maliyeti düşüldükten sonra fiili Operasyonel Brüt Kâr {op_profit:,.2f} TL "
        f"(Net kâr marjı: %{op_margin:.2f}) olarak kesinleşmiştir. "
        f"Tezgâhtaki doğrudan fire, satın alma yoluyla elde edilen brüt kârın {(sales_margin - op_margin):.2f} "
        f"puanlık kısmını eritmiştir."
    )
    paragraphs.append(p2)

    # Paragraf 3: Şube Karşılaştırması (İzleme Listesindeki Şube & Yetkili Bilgileriyle)
    if branches:
        total_monitored = briefing.get("total_branches_count", len(branches) + len(missing))
        best = chain.get("best_branch", "")
        lowest = chain.get("lowest_branch", "")
        by_name = {b.get("branch_name"): b for b in branches}
        best_mgr = (by_name.get(best) or {}).get("manager_name")
        low_mgr = (by_name.get(lowest) or {}).get("manager_name")
        best_lbl = f"{best} (Yetkili: {best_mgr})" if best_mgr else best
        low_lbl = f"{lowest} (Yetkili: {low_mgr})" if low_mgr else lowest
        p3 = (
            f"İzleme listesindeki {total_monitored} şubenin {len(branches)} tanesinden veri alınmıştır. "
            f"Şube performanslarında; {best_lbl} en yüksek ciro katkısını sağlarken, "
            f"{low_lbl} hedefin altında kalarak dikkat çekmiştir. "
            f"Fire kontrolünde şubeler arası disiplin farkı operasyonel marjlara doğrudan yansımıştır."
        )
        paragraphs.append(p3)

    # Paragraf 4: Risk ve Aksiyon Çağrısı
    urgent_skt = [s for s in skt_alerts if s.get("severity") in ["CRITICAL", "EXPIRED"]]
    if urgent_skt or actions:
        sample_names = [s.get("product_name") for s in urgent_skt[:3] if s.get("product_name")]
        sample_str = f" ({', '.join(sample_names)})" if sample_names else ""
        p4 = (
            f"Bugün yönetimin öncelikli gündeminde {len(urgent_skt)} adet SKT kritik ürün partisi{sample_str} ve "
            f"{len(actions)} adet operasyonel aksiyon maddesi bulunmaktadır. "
            f"Raf ömrü 3 günün altına inen riskli partiler için reyon önceliklendirmesi "
            f"veya şubeler arası dengeleme transferi ivedilikle planlanmalıdır."
        )
        paragraphs.append(p4)

    return "\n\n".join(paragraphs)


def generate_retail_ai_narrative(
    briefing: Dict[str, Any],
    provider: Optional[str] = None,
    allow_remote: bool = True,
    anonymize_entities: bool = False
) -> str:
    """Seçilen AI sağlayıcısına göre yönetici anlatım metni üretir (allowlist gizlilik korumalı)."""
    from backend.app.core.ai.router import ai_router
    from backend.app.core.ai.privacy_filter import AiPrivacyFilter

    prov = (provider or settings.AI_PROVIDER or "INTERNAL").upper()

    if prov == "INTERNAL" or not settings.AI_ENABLED:
        return generate_internal_retail_nlg(briefing)

    # Prompt oluşturulmadan önce allowlist gizlilik filtresinden geçir (ham veri/PII sızmasını önle)
    filtered_summary, _ = AiPrivacyFilter.filter_payload(
        {
            "report_date": briefing.get("report_date"),
            "chain_summary": briefing.get("chain_summary") or {},
            "branches": briefing.get("branches") or [],
            "missing_branches": briefing.get("missing_branches") or [],
            "skt_alerts_count": len(briefing.get("skt_alerts") or [])
        },
        anonymize_entities=anonymize_entities
    )

    prompt = (
        "Sen çok şubeli perakende zinciri genel müdür yardımcısısın. "
        "Aşağıda Python tarafından kuruşu kuruşuna hesaplanmış doğrulanmış günlük şube brifingi verileri bulunmaktadır. "
        "ASLA yeni sayı uydurma veya hesaplama yapma. Sadece bu rakamları kullanarak yönetim kurulu diliyle "
        "özetleyici, çarpıcı ve aksiyon odaklı 3 paragraflık bir sabah değerlendirmesi yaz:\n"
        f"{filtered_summary}"
    )

    system_prompt = (
        "Sen deneyimli bir perakende operasyon direktörüsün. "
        "Yalnızca verilen doğrulanmış verileri kullan; asla yeni sayı veya iddia uydurma."
    )

    res = ai_router.route_and_generate(
        system_prompt=system_prompt,
        user_prompt=prompt,
        context=briefing,
        preferred_provider=prov,
        allow_remote=allow_remote,
        privacy_filter_enabled=True,
        anonymize_entities=anonymize_entities
    )
    return res.get("text") or generate_internal_retail_nlg(briefing)

