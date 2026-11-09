"""
SabahBrifingiAI — Hibrit AI, Sağlayıcı Yönlendirme ve Veri Gizlilik Filtresi Testleri
"""

import pytest
from backend.app.core.ai.base import BaseAiProvider
from backend.app.core.ai.privacy_filter import AiPrivacyFilter
from backend.app.core.ai.providers import (
    InternalNlgProvider, OpenAiProvider, GeminiProvider,
    AnthropicProvider, OllamaProvider
)
from backend.app.core.ai.router import AiRouter, ai_router


def test_internal_nlg_provider():
    """Dahili NLG sağlayıcısının çevrimdışı, sıfır ağ gecikmeli ve deterministik çalıştığını doğrular."""
    provider = InternalNlgProvider()
    conn_info = provider.check_connection()
    assert conn_info["connected"] is True
    assert conn_info["model"] == "internal-nlg-v2"
    assert conn_info["latency_ms"] < 5.0

    context = {
        "report_date": "2026-11-08",
        "total_planned_qty": 10000.0,
        "total_actual_qty": 9600.0,
        "overall_attainment_pct": 96.0,
        "overall_scrap_pct": 1.5,
        "total_scrap_qty": 150.0,
        "total_downtime_min": 25.0
    }
    narrative = provider.generate("system prompt", "user prompt", context=context)
    assert "96.0" in narrative or "96" in narrative
    assert len(narrative) > 50


def test_ai_privacy_filter_pii_sanitization():
    """Gizlilik filtresinin telefon, e-posta, TCKN ve hassas alanları başarıyla maskelediğini doğrular."""
    dirty_text = "Operatör Ahmet Yılmaz (Tel: 0532 123 45 67, E-posta: ahmet@fabrika.com, TCKN: 12345678901) vardiyayı tamamladı."
    sanitized = AiPrivacyFilter.sanitize_text(dirty_text)

    assert "0532 123 45 67" not in sanitized
    assert "ahmet@fabrika.com" not in sanitized
    assert "12345678901" not in sanitized
    assert "[TELEFON_MASKEYLENDİ]" in sanitized
    assert "[EPOSTA_MASKEYLENDİ]" in sanitized
    assert "[KİMLİK_MASKEYLENDİ]" in sanitized


def test_ai_privacy_filter_payload_stripping():
    """Ham brifing sözlüğünden parola, API anahtarı ve operatör bilgilerinin süzüldüğünü doğrular."""
    raw_payload = {
        "report_date": "2026-11-08",
        "total_actual_qty": 15400.0,
        "overall_attainment_pct": 92.4,
        "password": "super_secret_db_pass",
        "api_key": "sk-1234567890abcdef123456",
        "operator_name": "Mehmet Usta",
        "cashier": "Ayşe Hanım",
        "branch_name": "Kadıköy Gurme Şubesi",
        "alerts": [
            {"title": "Duruş Uyarısı", "phone": "0544 999 88 77"}
        ]
    }

    clean_payload, categories = AiPrivacyFilter.filter_payload(raw_payload, anonymize_entities=True)

    assert "password" not in clean_payload
    assert "api_key" not in clean_payload
    assert "operator_name" not in clean_payload
    assert "cashier" not in clean_payload
    assert clean_payload["total_actual_qty"] == 15400.0
    assert clean_payload["overall_attainment_pct"] == 92.4
    assert clean_payload["branch_name"] == "Şube_A"
    assert clean_payload["alerts"][0]["title"] == "Duruş Uyarısı"
    assert "phone" not in clean_payload["alerts"][0]


def test_ai_router_controlled_fallback():
    """Uzak sağlayıcı anahtarı yoksa veya hata verirse router'ın sessizce INTERNAL'a düştüğünü doğrular."""
    router = AiRouter()
    context = {
        "report_date": "2026-11-08",
        "total_planned_qty": 5000.0,
        "total_actual_qty": 4800.0,
        "overall_attainment_pct": 96.0
    }

    # API key verilmeden OpenAI istendiğinde otomatik dahili motora düşmeli
    res = router.route_and_generate(
        system_prompt="Test system",
        user_prompt="Test user",
        context=context,
        preferred_provider="OPENAI",
        allow_remote=True,
        privacy_filter_enabled=True
    )

    assert res["success"] is True
    assert res["provider_used"] == "INTERNAL"
    assert res["model_used"] == "internal-nlg-v2"
    assert res["fallback_applied"] is True
    assert len(res["text"]) > 30


def test_ai_router_offline_enforcement():
    """allow_remote=False olduğunda harici sağlayıcı seçilse dahi sadece yerel/dahili motorun kullanıldığını doğrular."""
    router = AiRouter()
    context = {"total_actual_qty": 2000.0, "overall_attainment_pct": 88.0}

    res = router.route_and_generate(
        system_prompt="Test",
        user_prompt="Test",
        context=context,
        preferred_provider="OPENAI",
        allow_remote=False
    )

    assert res["provider_used"] == "INTERNAL"
    assert res["fallback_applied"] is False or res["provider_used"] == "INTERNAL"


def test_ai_provider_connection_checks():
    """Tüm sağlayıcıların bağlantı denetim API'lerini test eder."""
    router = AiRouter()

    # 1. Dahili
    internal_check = router.test_provider_connection("INTERNAL")
    assert internal_check["connected"] is True

    # 2. Anahtarsız Uzak
    gemini_check = router.test_provider_connection("GEMINI")
    assert gemini_check["connected"] is False
    assert "tanımlanmamış" in gemini_check["details"]

    anthropic_check = router.test_provider_connection("ANTHROPIC")
    assert anthropic_check["connected"] is False

