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


def test_decimal_preserved_and_secrets_scrubbed_in_privacy_filter():
    """Decimal KPI değerleri korunmalı; çıplak API anahtarları, DB URI ve açık adres maskelenmeli."""
    from decimal import Decimal

    raw = {
        "report_date": "2026-11-15",
        "gross_turnover": Decimal("70000.50"),
        "direct_spoilage_rate_pct": Decimal("2.45"),
        "connection_string": "postgresql://erp_user:Secret123@10.0.0.5:5432/erp_prod",
        "customer_name": "Ali Veli",
        "open_address": "Bağdat Cad. No:10 Kadıköy",
        "unlisted_secret_field": "asla_gitmemeli"
    }
    clean, cats = AiPrivacyFilter.filter_payload(raw)
    assert clean["gross_turnover"] == Decimal("70000.50")
    assert clean["direct_spoilage_rate_pct"] == Decimal("2.45")
    assert "connection_string" not in clean
    assert "customer_name" not in clean
    assert "open_address" not in clean
    assert "unlisted_secret_field" not in clean

    dirty = (
        "Anahtar: sk-proj-abc1234567890XYZ999, "
        "Gemini: AIzaSyD1234567890abcdefGHIJKL, "
        "DB: postgresql://admin:Sifre99@192.168.1.10/prod, "
        "Adres: Bağdat Caddesi No:44 Kadıköy İstanbul"
    )
    scrubbed = AiPrivacyFilter.sanitize_text(dirty)
    assert "sk-proj-abc1234567890XYZ999" not in scrubbed
    assert "AIzaSyD1234567890abcdefGHIJKL" not in scrubbed
    assert "Sifre99" not in scrubbed
    assert "Bağdat Caddesi" not in scrubbed


def test_system_prompt_messages_and_extra_context_privacy_filtered():
    """Uzak AI çağrısında system_prompt, user_prompt, geçmiş mesajlar ve ek context filtrelenmeli."""
    from unittest.mock import MagicMock

    router = AiRouter()
    captured = {}

    fake_remote = MagicMock()
    fake_remote.api_key = "sk-test-fake-key-1234567890"
    fake_remote.get_model_info.return_value = {
        "provider_id": "OPENAI",
        "model_name": "gpt-4o-mini",
        "requires_api_key": True
    }

    def _capture_gen(system_prompt, user_prompt, context=None, **kwargs):
        captured["system_prompt"] = system_prompt
        captured["user_prompt"] = user_prompt
        captured["context"] = context
        captured["messages"] = kwargs.get("messages")
        captured["extra_context"] = kwargs.get("extra_context")
        return "Doğrulanmış özet brifing metni başarıyla oluşturuldu."

    fake_remote.generate.side_effect = _capture_gen
    fake_remote.validate_response.return_value = True
    router._providers["OPENAI"] = fake_remote

    res = router.route_and_generate(
        system_prompt="Yönetici e-posta: patron@sirket.com tel: 0532 111 22 33 key=sk-ant-secretkey123456789",
        user_prompt="Müşteri TCKN: 12345678901 için özet yaz.",
        context={"gross_turnover": 70000.0, "password": "gizli", "customer_phone": "0533 999 88 77"},
        preferred_provider="OPENAI",
        allow_remote=True,
        privacy_filter_enabled=True,
        messages=[{"role": "user", "content": "Önceki mesaj: a@b.com ve postgresql://u:p@db/live"}],
        extra_context={"overall_attainment_pct": 94.5, "erp_password": "secret"}
    )

    assert res["provider_used"] == "OPENAI"
    assert "patron@sirket.com" not in captured["system_prompt"]
    assert "0532 111 22 33" not in captured["system_prompt"]
    assert "sk-ant-secretkey123456789" not in captured["system_prompt"]
    assert "12345678901" not in captured["user_prompt"]
    assert "password" not in captured["context"]
    assert "customer_phone" not in captured["context"]
    assert "a@b.com" not in captured["messages"][0]["content"]
    assert "postgresql://u:p@db/live" not in captured["messages"][0]["content"]
    assert "erp_password" not in captured["extra_context"]
    assert captured["extra_context"]["overall_attainment_pct"] == 94.5


def test_offline_mode_never_calls_remote_and_prefers_ollama_then_internal():
    """allow_remote=False olduğunda uzak API asla çağrılmaz; önce Ollama, hata verirse INTERNAL devreye girer."""
    from unittest.mock import MagicMock

    router = AiRouter()
    remote_mock = MagicMock()
    remote_mock.api_key = "sk-live-should-never-be-called-123456789"
    remote_mock.get_model_info.return_value = {"provider_id": "OPENAI", "model_name": "gpt-4o", "requires_api_key": True}
    router._providers["OPENAI"] = remote_mock

    # Senaryo A: Ollama ayakta -> çevrimdışı modda Ollama kullanılır, OpenAI çağrılmaz
    ollama_ok = MagicMock()
    ollama_ok.get_model_info.return_value = {"provider_id": "OLLAMA", "model_name": "qwen2.5:7b", "requires_api_key": False}
    ollama_ok.generate.return_value = "Yerel Ollama çevrimdışı brifing yorumu."
    ollama_ok.validate_response.return_value = True
    router._providers["OLLAMA"] = ollama_ok

    res_a = router.route_and_generate(
        system_prompt="Sys", user_prompt="Usr",
        context={"total_actual_qty": 1000.0},
        preferred_provider="OPENAI",
        allow_remote=False
    )
    assert res_a["provider_used"] == "OLLAMA"
    remote_mock.generate.assert_not_called()

    # Senaryo B: Ollama başarısız -> INTERNAL fallback devreye girer, OpenAI yine çağrılmaz
    ollama_fail = MagicMock()
    ollama_fail.get_model_info.return_value = {"provider_id": "OLLAMA", "model_name": "qwen2.5:7b", "requires_api_key": False}
    ollama_fail.generate.side_effect = RuntimeError("Ollama bağlantı reddedildi")
    router._providers["OLLAMA"] = ollama_fail

    res_b = router.route_and_generate(
        system_prompt="Sys", user_prompt="Usr",
        context={"total_actual_qty": 1000.0, "overall_attainment_pct": 91.0},
        preferred_provider="OPENAI",
        allow_remote=False
    )
    assert res_b["provider_used"] == "INTERNAL"
    assert res_b["fallback_applied"] is True
    remote_mock.generate.assert_not_called()


def test_api_keys_never_logged_and_gemini_uses_header_not_url(caplog):
    """API anahtarları loglara yazılmaz ve Gemini anahtarı URL query string yerine header'da gönderir."""
    import logging
    from unittest.mock import patch, MagicMock
    import httpx

    secret_key = "AIzaSySecretKeyDoNotLog1234567890"
    gem = GeminiProvider(api_key=secret_key, model="gemini-1.5-flash")

    captured_call = {}

    def _fake_post(url, headers=None, json=None):
        captured_call["url"] = url
        captured_call["headers"] = headers
        resp = MagicMock()
        resp.status_code = 200
        resp.raise_for_status.return_value = None
        resp.json.return_value = {"candidates": [{"content": {"parts": [{"text": "Başarılı Gemini yanıtı."}]}}]}
        return resp

    with patch.object(httpx.Client, "post", side_effect=_fake_post):
        out = gem.generate("sys", "usr")
        assert "Başarılı Gemini yanıtı" in out
        assert secret_key not in captured_call["url"]
        assert "?key=" not in captured_call["url"]
        assert captured_call["headers"]["x-goog-api-key"] == secret_key

    # Hata durumunda loglarda API anahtarı sızmamalı
    router = AiRouter()
    failing_prov = MagicMock()
    failing_prov.api_key = secret_key
    failing_prov.get_model_info.return_value = {"provider_id": "GEMINI", "model_name": "gemini", "requires_api_key": True}
    failing_prov.generate.side_effect = RuntimeError(f"Request failed with key={secret_key}")
    router._providers["GEMINI"] = failing_prov

    ollama_down = MagicMock()
    ollama_down.get_model_info.return_value = {"provider_id": "OLLAMA", "model_name": "qwen", "requires_api_key": False}
    ollama_down.generate.side_effect = RuntimeError("down")
    router._providers["OLLAMA"] = ollama_down

    with caplog.at_level(logging.WARNING, logger="sabahbrifingi.ai.router"):
        res = router.route_and_generate(
            system_prompt="sys", user_prompt="usr",
            context={"total_actual_qty": 500.0},
            preferred_provider="GEMINI",
            allow_remote=True
        )
        assert res["provider_used"] == "INTERNAL"
        assert secret_key not in (res.get("last_error") or "")
        for rec in caplog.records:
            assert secret_key not in rec.message


def test_provider_timeout_and_retry_recovery():
    """Geçici timeout / 503 hatasında sağlayıcı retry mekanizması başarıyla toparlanmalı."""
    from unittest.mock import patch, MagicMock
    import httpx

    prov = OpenAiProvider(api_key="sk-retry-test-1234567890abcdef", model="gpt-4o-mini")
    calls = {"n": 0}

    def _flaky_post(url, headers=None, json=None):
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ReadTimeout("Transient timeout")
        resp = MagicMock()
        resp.status_code = 200
        resp.raise_for_status.return_value = None
        resp.json.return_value = {"choices": [{"message": {"content": "Retry sonrası başarılı yanıt."}}]}
        return resp

    with patch.object(httpx.Client, "post", side_effect=_flaky_post):
        out = prov.generate("sys", "usr", max_retries=2, timeout=2.0)
        assert calls["n"] == 2
        assert "Retry sonrası başarılı yanıt" in out

