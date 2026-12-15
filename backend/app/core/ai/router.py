"""
SabahBrifingiAI — Akıllı Hibrit AI Yönlendiricisi (AI Router)
Kullanıcının tercihlerine, internet bağlantısına ve yerel donanım durumuna göre
en uygun AI sağlayıcısını seçer ve kontrollü fallback (kademeli geri çekilme) uygular.

Yönlendirme Hiyerarşisi:
1. Tercih Edilen Uzak AI (OpenAI / Gemini / Anthropic) [İnternet ve İzin Varsa]
2. Fallback 1: Yerel Açık Kaynak AI (Ollama / Llama 3 / Qwen) [Yerel Model Varsa]
3. Fallback 2: Dahili Deterministik Zekâ Motoru (%100 Çevrimdışı / Sıfır Halüsinasyon)
"""

import time
import logging
from typing import Dict, Any, Optional, List
from backend.app.core.config import settings
from backend.app.core.ai.base import BaseAiProvider
from backend.app.core.ai.privacy_filter import AiPrivacyFilter
from backend.app.core.ai.providers import (
    InternalNlgProvider, OpenAiProvider, GeminiProvider,
    AnthropicProvider, OllamaProvider
)

logger = logging.getLogger("sabahbrifingi.ai.router")

REMOTE_PROVIDERS = {"OPENAI", "GEMINI", "ANTHROPIC"}


class AiRouter:
    """Merkezi AI Yönlendirici ve Sağlayıcı Yöneticisi."""

    def __init__(self):
        self._providers: Dict[str, BaseAiProvider] = {}
        self._register_default_providers()

    def _register_default_providers(self):
        """Varsayılan sağlayıcı havuzunu oluşturur."""
        self._providers["INTERNAL"] = InternalNlgProvider()
        self._providers["OPENAI"] = OpenAiProvider(
            api_key=settings.OPENAI_API_KEY,
            model=settings.OPENAI_MODEL
        )
        self._providers["GEMINI"] = GeminiProvider(
            api_key=getattr(settings, "GEMINI_API_KEY", None),
            model=getattr(settings, "GEMINI_MODEL", "gemini-1.5-flash")
        )
        self._providers["ANTHROPIC"] = AnthropicProvider(
            api_key=getattr(settings, "ANTHROPIC_API_KEY", None),
            model=getattr(settings, "ANTHROPIC_MODEL", "claude-3-5-haiku-latest")
        )
        self._providers["OLLAMA"] = OllamaProvider(
            endpoint_url=settings.LOCAL_LLM_URL or "http://localhost:11434",
            model=getattr(settings, "OLLAMA_MODEL", "qwen2.5:7b-instruct")
        )

    def get_provider(self, provider_id: str) -> Optional[BaseAiProvider]:
        return self._providers.get(provider_id.upper())

    def list_available_providers(self) -> List[Dict[str, Any]]:
        """Tüm kayıtlı sağlayıcıların durum ve yetenek listesini döner."""
        result = []
        for pid, prov in self._providers.items():
            info = prov.get_model_info()
            result.append(info)
        return result

    def test_provider_connection(self, provider_id: str, **kwargs) -> Dict[str, Any]:
        """Belirli bir sağlayıcının bağlantısını test eder."""
        pid = provider_id.upper()
        prov = self.get_provider(pid)
        if not prov:
            return {"connected": False, "latency_ms": 0.0, "details": f"Bilinmeyen sağlayıcı: {provider_id}", "model": ""}
        if kwargs:
            prov.initialize(kwargs)
        return prov.check_connection()

    def route_and_generate(
        self,
        system_prompt: str,
        user_prompt: str,
        context: Optional[Dict[str, Any]] = None,
        preferred_provider: Optional[str] = None,
        allow_remote: bool = True,
        privacy_filter_enabled: bool = True,
        anonymize_entities: bool = False,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Görevi uygun AI sağlayıcısına yönlendirir ve kontrollü fallback ile metin üretir.
        Döner:
        {
            "text": str,
            "provider_used": str,
            "model_used": str,
            "latency_ms": float,
            "fallback_applied": bool,
            "privacy_filtered": bool,
            "transferred_categories": List[str]
        }
        """
        t0 = time.perf_counter()
        target_provider_id = (preferred_provider or getattr(settings, "AI_PROVIDER", "INTERNAL")).upper()
        ctx = context or {}

        # 1. Veri Gizlilik Filtresi (Privacy Filter — system_prompt, user_prompt, context, geçmiş mesajlar ve ek bağlam dahil)
        clean_ctx = ctx
        safe_system_prompt = system_prompt
        safe_user_prompt = user_prompt
        safe_kwargs = dict(kwargs)
        transferred_categories: List[str] = []

        if privacy_filter_enabled and target_provider_id not in ("INTERNAL",):
            clean_ctx, transferred_categories = AiPrivacyFilter.filter_payload(
                ctx, anonymize_entities=anonymize_entities
            )
            safe_system_prompt = AiPrivacyFilter.sanitize_text(system_prompt)
            safe_user_prompt = AiPrivacyFilter.sanitize_text(user_prompt)

            if "messages" in safe_kwargs and isinstance(safe_kwargs["messages"], list):
                safe_kwargs["messages"] = AiPrivacyFilter.sanitize_messages(safe_kwargs["messages"])
            if "history" in safe_kwargs and isinstance(safe_kwargs["history"], list):
                safe_kwargs["history"] = AiPrivacyFilter.sanitize_messages(safe_kwargs["history"])
            if "extra_context" in safe_kwargs:
                ec = safe_kwargs["extra_context"]
                if isinstance(ec, dict):
                    safe_kwargs["extra_context"], extra_cats = AiPrivacyFilter.filter_payload(
                        ec, anonymize_entities=anonymize_entities
                    )
                    transferred_categories = sorted(set(transferred_categories + extra_cats))
                elif isinstance(ec, str):
                    safe_kwargs["extra_context"] = AiPrivacyFilter.sanitize_text(ec)

        # 2. Yönlendirme Zincirini Belirle
        chain: List[str] = []
        if target_provider_id == "INTERNAL":
            chain = ["INTERNAL"]
        elif not allow_remote:
            # Çevrimdışı / uzak AI kapalı: Uzak sağlayıcılar KESİNLİKLE çağrılmaz; Yerel Ollama -> INTERNAL
            chain = ["OLLAMA", "INTERNAL"]
        elif target_provider_id in REMOTE_PROVIDERS:
            # Uzak -> Yerel Ollama -> Dahili NLG
            chain = [target_provider_id, "OLLAMA", "INTERNAL"]
        elif target_provider_id == "OLLAMA":
            # Yerel Ollama -> Dahili NLG
            chain = ["OLLAMA", "INTERNAL"]
        else:
            chain = ["INTERNAL"]

        # 3. Zincir Boyunca Deneme ve Kontrollü Fallback
        last_error: Optional[str] = None
        fallback_events: List[Dict[str, Any]] = []

        for idx, pid in enumerate(chain):
            # Ek güvenlik bariyeri: allow_remote=False ise uzak sağlayıcıyı kesinlikle atla
            if not allow_remote and pid in REMOTE_PROVIDERS:
                continue

            prov = self.get_provider(pid)
            if not prov:
                continue

            # Uzak sağlayıcı ama API key yoksa kontrollü geçiş yap ve logla
            info = prov.get_model_info()
            if info.get("requires_api_key") and not getattr(prov, "api_key", None):
                reason = f"{pid} API anahtarı tanımlı değil; sonraki sağlayıcıya geçiliyor."
                logger.info("AI_ROUTER_SKIP | provider=%s | reason=%s", pid, reason)
                fallback_events.append({"provider": pid, "status": "SKIPPED_NO_KEY"})
                continue

            try:
                call_system = system_prompt if pid == "INTERNAL" else safe_system_prompt
                call_user = user_prompt if pid == "INTERNAL" else safe_user_prompt
                call_ctx = ctx if pid == "INTERNAL" else clean_ctx

                # Yerel Ollama fallback adımı hızlı zaman aşımı ile denenir
                call_kwargs = dict(safe_kwargs)
                if pid == "OLLAMA" and "timeout" not in call_kwargs:
                    call_kwargs["timeout"] = 3.0 if idx > 0 or not allow_remote else 15.0

                narrative = prov.generate(
                    system_prompt=call_system,
                    user_prompt=call_user,
                    context=call_ctx,
                    **call_kwargs
                )
                if prov.validate_response(narrative, call_ctx):
                    latency = round((time.perf_counter() - t0) * 1000, 1)
                    is_fallback = (pid != target_provider_id) if target_provider_id != "INTERNAL" else False
                    if is_fallback:
                        logger.warning(
                            "AI_ROUTER_FALLBACK_SUCCESS | preferred=%s | used=%s | latency_ms=%.1f",
                            target_provider_id, pid, latency
                        )
                    return {
                        "text": narrative,
                        "provider_used": pid,
                        "model_used": info.get("model_name", "standard"),
                        "latency_ms": latency,
                        "fallback_applied": is_fallback,
                        "fallback_events": fallback_events,
                        "privacy_filtered": (privacy_filter_enabled and pid != "INTERNAL"),
                        "transferred_categories": transferred_categories if pid != "INTERNAL" else [],
                        "last_error": last_error,
                        "success": True
                    }
            except Exception as e:
                safe_err = AiPrivacyFilter.scrub_secrets_from_log(str(e))
                last_error = safe_err
                fallback_events.append({"provider": pid, "status": "FAILED", "error": safe_err})
                logger.warning(
                    "AI_ROUTER_PROVIDER_FAILED | provider=%s | error=%s",
                    pid, safe_err
                )
                continue

        # Son çare: Dahili NLG garantili üretici
        internal_prov = self._providers["INTERNAL"]
        narrative = internal_prov.generate(system_prompt, user_prompt, context=ctx)
        latency = round((time.perf_counter() - t0) * 1000, 1)
        logger.warning(
            "AI_ROUTER_INTERNAL_FALLBACK | preferred=%s | latency_ms=%.1f | last_error=%s",
            target_provider_id, latency, last_error
        )
        return {
            "text": narrative,
            "provider_used": "INTERNAL",
            "model_used": "internal-nlg-v2",
            "latency_ms": latency,
            "fallback_applied": True,
            "fallback_events": fallback_events,
            "privacy_filtered": False,
            "transferred_categories": [],
            "last_error": last_error,
            "success": True
        }


# Singleton Global Router
ai_router = AiRouter()

