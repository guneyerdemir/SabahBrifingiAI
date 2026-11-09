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
from typing import Dict, Any, Optional, List
from backend.app.core.config import settings
from backend.app.core.ai.base import BaseAiProvider
from backend.app.core.ai.privacy_filter import AiPrivacyFilter
from backend.app.core.ai.providers import (
    InternalNlgProvider, OpenAiProvider, GeminiProvider,
    AnthropicProvider, OllamaProvider
)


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

        # 1. Veri Gizlilik Filtresi (Privacy Filter)
        clean_ctx = ctx
        transferred_categories = []
        if privacy_filter_enabled and target_provider_id not in ("INTERNAL",):
            clean_ctx, transferred_categories = AiPrivacyFilter.filter_payload(
                ctx, anonymize_entities=anonymize_entities
            )
            # user_prompt içindeki metin alanlarını da temizle
            user_prompt = AiPrivacyFilter.sanitize_text(user_prompt)

        # 2. Yönlendirme Zincirini Belirle
        chain: List[str] = []
        if target_provider_id == "INTERNAL" or not allow_remote:
            chain = ["INTERNAL"]
        elif target_provider_id in ("OPENAI", "GEMINI", "ANTHROPIC"):
            # Uzak -> Yerel Ollama -> Dahili NLG
            chain = [target_provider_id, "OLLAMA", "INTERNAL"]
        elif target_provider_id == "OLLAMA":
            # Yerel Ollama -> Dahili NLG
            chain = ["OLLAMA", "INTERNAL"]
        else:
            chain = ["INTERNAL"]

        # 3. Zincir Boyunca Deneme ve Fallback
        last_error = None
        for idx, pid in enumerate(chain):
            prov = self.get_provider(pid)
            if not prov:
                continue

            # Eğer uzak sağlayıcı ama API key yoksa sessizce sonraki adıma geç
            info = prov.get_model_info()
            if info.get("requires_api_key") and not getattr(prov, "api_key", None):
                continue

            try:
                narrative = prov.generate(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    context=clean_ctx,
                    **kwargs
                )
                if prov.validate_response(narrative, clean_ctx):
                    latency = round((time.perf_counter() - t0) * 1000, 1)
                    return {
                        "text": narrative,
                        "provider_used": pid,
                        "model_used": info.get("model_name", "standard"),
                        "latency_ms": latency,
                        "fallback_applied": (idx > 0),
                        "privacy_filtered": privacy_filter_enabled,
                        "transferred_categories": transferred_categories,
                        "success": True
                    }
            except Exception as e:
                last_error = str(e)
                continue

        # Son çare: Dahili NLG garantili üretici
        internal_prov = self._providers["INTERNAL"]
        narrative = internal_prov.generate(system_prompt, user_prompt, context=ctx)
        latency = round((time.perf_counter() - t0) * 1000, 1)
        return {
            "text": narrative,
            "provider_used": "INTERNAL",
            "model_used": "internal-nlg-v2",
            "latency_ms": latency,
            "fallback_applied": True,
            "privacy_filtered": False,
            "transferred_categories": [],
            "last_error": last_error,
            "success": True
        }


# Singleton Global Router
ai_router = AiRouter()

