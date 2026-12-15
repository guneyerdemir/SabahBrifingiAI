"""
SabahBrifingiAI — Somut AI Sağlayıcı Adaptörleri (AI Providers)
- InternalNlgProvider: Dahili Deterministik Zekâ Motoru (%100 Çevrimdışı, Sıfır Halüsinasyon)
- OpenAiProvider: GPT-4o / GPT-4o-mini
- GeminiProvider: Google Gemini API (gemini-1.5-flash / gemini-2.0)
- AnthropicProvider: Claude 3.5 Sonnet / Haiku
- OllamaProvider: Yerel LLM Çalışma Zamanı (Llama 3.1, Mistral, Qwen)
"""

import time
import logging
from typing import Dict, Any, Optional, Callable
import httpx

from backend.app.core.ai.base import BaseAiProvider
from backend.app.core.ai.privacy_filter import AiPrivacyFilter

logger = logging.getLogger("sabahbrifingi.ai.providers")


def _execute_with_retry(
    func: Callable[[], httpx.Response],
    max_retries: int = 2,
    backoff_base: float = 0.25
) -> httpx.Response:
    """Geçici ağ zaman aşımı ve 429/5xx hatalarında kontrollü tekrar deneme (retry) uygular."""
    last_exc: Optional[Exception] = None
    attempts = max(1, int(max_retries) + 1)
    for attempt in range(attempts):
        try:
            resp = func()
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < attempts - 1:
                time.sleep(backoff_base * (2 ** attempt))
                continue
            return resp
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            last_exc = exc
            if attempt < attempts - 1:
                time.sleep(backoff_base * (2 ** attempt))
                continue
            raise RuntimeError(AiPrivacyFilter.scrub_secrets_from_log(str(exc))) from exc
    if last_exc:
        raise RuntimeError(AiPrivacyFilter.scrub_secrets_from_log(str(last_exc))) from last_exc
    raise RuntimeError("AI sağlayıcı isteği tamamlanamadı.")


class InternalNlgProvider(BaseAiProvider):
    """
    Dahili kural tabanlı doğal dil üretim (NLG) motoru.
    İnternet bağlantısı, harici bağımlılık veya GPU gerektirmez.
    """
    def __init__(self):
        super().__init__(provider_id="INTERNAL", display_name="Dahili Deterministik Zekâ Motoru")
        self.is_initialized = True

    def initialize(self, config: Dict[str, Any]) -> None:
        self.is_initialized = True

    def check_connection(self) -> Dict[str, Any]:
        return {
            "connected": True,
            "latency_ms": 0.1,
            "details": "%100 Çevrimdışı ve Yerel Deterministik Motor Aktif",
            "model": "internal-nlg-v2"
        }

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        context: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> str:
        ctx = context or {}
        # Eğer perakende brifingi verisi geldiyse perakende şablonunu kullan
        if "chain_summary" in ctx or ctx.get("module") == "RETAIL":
            from backend.app.reporting.retail_ai_narrative import generate_internal_retail_nlg
            return generate_internal_retail_nlg(ctx)
        else:
            from backend.app.reporting.ai_assistant import generate_internal_nlg_narrative
            return generate_internal_nlg_narrative(ctx)

    def get_model_info(self) -> Dict[str, Any]:
        return {
            "provider_id": "INTERNAL",
            "display_name": self.display_name,
            "type": "LOCAL_DETERMINISTIC",
            "model_name": "internal-nlg-v2",
            "requires_api_key": False
        }


class OpenAiProvider(BaseAiProvider):
    """OpenAI API Sağlayıcısı (GPT-4o, GPT-4o-mini)."""

    def __init__(self, api_key: Optional[str] = None, model: str = "gpt-4o-mini", base_url: str = "https://api.openai.com/v1"):
        super().__init__(provider_id="OPENAI", display_name="OpenAI (GPT-4o)")
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")

    def initialize(self, config: Dict[str, Any]) -> None:
        if "api_key" in config:
            self.api_key = config["api_key"]
        if "model" in config:
            self.model = config["model"]
        if "base_url" in config:
            self.base_url = config["base_url"].rstrip("/")
        self.is_initialized = bool(self.api_key)

    def check_connection(self) -> Dict[str, Any]:
        if not self.api_key:
            return {"connected": False, "latency_ms": 0.0, "details": "API anahtarı tanımlanmamış.", "model": self.model}
        t0 = time.perf_counter()
        try:
            with httpx.Client(timeout=8.0) as client:
                resp = client.get(
                    f"{self.base_url}/models",
                    headers={"Authorization": f"Bearer {self.api_key}"}
                )
                latency = round((time.perf_counter() - t0) * 1000, 1)
                if resp.status_code == 200:
                    return {"connected": True, "latency_ms": latency, "details": "OpenAI API bağlantısı başarılı.", "model": self.model}
                return {"connected": False, "latency_ms": latency, "details": AiPrivacyFilter.scrub_secrets_from_log(f"HTTP {resp.status_code}: {resp.text[:120]}"), "model": self.model}
        except Exception as e:
            return {"connected": False, "latency_ms": 0.0, "details": f"Bağlantı hatası: {AiPrivacyFilter.scrub_secrets_from_log(str(e))}", "model": self.model}

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        context: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> str:
        if not self.api_key:
            raise ValueError("OpenAI API anahtarı eksik.")

        url = f"{self.base_url}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}"
        }
        history = kwargs.get("messages") or []
        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(history)
        messages.append({"role": "user", "content": user_prompt})
        body = {
            "model": self.model,
            "messages": messages,
            "temperature": kwargs.get("temperature", 0.3),
            "max_tokens": kwargs.get("max_tokens", 600)
        }
        timeout = float(kwargs.get("timeout", 15.0))
        max_retries = int(kwargs.get("max_retries", 2))

        with httpx.Client(timeout=timeout) as client:
            resp = _execute_with_retry(
                lambda: client.post(url, headers=headers, json=body),
                max_retries=max_retries
            )
            try:
                resp.raise_for_status()
            except httpx.HTTPStatusError as he:
                raise RuntimeError(AiPrivacyFilter.scrub_secrets_from_log(str(he))) from he
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()

    def get_model_info(self) -> Dict[str, Any]:
        return {
            "provider_id": "OPENAI",
            "display_name": self.display_name,
            "type": "REMOTE_CLOUD",
            "model_name": self.model,
            "requires_api_key": True
        }


class GeminiProvider(BaseAiProvider):
    """Google Gemini API Sağlayıcısı (gemini-1.5-flash / gemini-2.0)."""

    def __init__(self, api_key: Optional[str] = None, model: str = "gemini-1.5-flash"):
        super().__init__(provider_id="GEMINI", display_name="Google Gemini")
        self.api_key = api_key
        self.model = model

    def initialize(self, config: Dict[str, Any]) -> None:
        if "api_key" in config:
            self.api_key = config["api_key"]
        if "model" in config:
            self.model = config["model"]
        self.is_initialized = bool(self.api_key)

    def check_connection(self) -> Dict[str, Any]:
        if not self.api_key:
            return {"connected": False, "latency_ms": 0.0, "details": "Gemini API anahtarı tanımlanmamış.", "model": self.model}
        t0 = time.perf_counter()
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}"
            headers = {"x-goog-api-key": self.api_key}
            with httpx.Client(timeout=8.0) as client:
                resp = client.get(url, headers=headers)
                latency = round((time.perf_counter() - t0) * 1000, 1)
                if resp.status_code == 200:
                    return {"connected": True, "latency_ms": latency, "details": "Google Gemini API bağlantısı başarılı.", "model": self.model}
                return {"connected": False, "latency_ms": latency, "details": AiPrivacyFilter.scrub_secrets_from_log(f"HTTP {resp.status_code}: {resp.text[:120]}"), "model": self.model}
        except Exception as e:
            return {"connected": False, "latency_ms": 0.0, "details": f"Bağlantı hatası: {AiPrivacyFilter.scrub_secrets_from_log(str(e))}", "model": self.model}

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        context: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> str:
        if not self.api_key:
            raise ValueError("Gemini API anahtarı eksik.")

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self.api_key
        }
        body = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": kwargs.get("temperature", 0.3),
                "maxOutputTokens": kwargs.get("max_tokens", 600)
            }
        }
        timeout = float(kwargs.get("timeout", 15.0))
        max_retries = int(kwargs.get("max_retries", 2))

        with httpx.Client(timeout=timeout) as client:
            resp = _execute_with_retry(
                lambda: client.post(url, headers=headers, json=body),
                max_retries=max_retries
            )
            try:
                resp.raise_for_status()
            except httpx.HTTPStatusError as he:
                raise RuntimeError(AiPrivacyFilter.scrub_secrets_from_log(str(he))) from he
            data = resp.json()
            candidates = data.get("candidates", [])
            if candidates and "content" in candidates[0]:
                return candidates[0]["content"]["parts"][0]["text"].strip()
            raise ValueError("Gemini geçerli bir yanıt üretmedi.")

    def get_model_info(self) -> Dict[str, Any]:
        return {
            "provider_id": "GEMINI",
            "display_name": self.display_name,
            "type": "REMOTE_CLOUD",
            "model_name": self.model,
            "requires_api_key": True
        }


class AnthropicProvider(BaseAiProvider):
    """Anthropic Claude API Sağlayıcısı (claude-3-5-haiku / sonnet)."""

    def __init__(self, api_key: Optional[str] = None, model: str = "claude-3-5-haiku-latest"):
        super().__init__(provider_id="ANTHROPIC", display_name="Anthropic Claude")
        self.api_key = api_key
        self.model = model

    def initialize(self, config: Dict[str, Any]) -> None:
        if "api_key" in config:
            self.api_key = config["api_key"]
        if "model" in config:
            self.model = config["model"]
        self.is_initialized = bool(self.api_key)

    def check_connection(self) -> Dict[str, Any]:
        if not self.api_key:
            return {"connected": False, "latency_ms": 0.0, "details": "Anthropic API anahtarı tanımlanmamış.", "model": self.model}
        t0 = time.perf_counter()
        try:
            with httpx.Client(timeout=8.0) as client:
                resp = client.get(
                    "https://api.anthropic.com/v1/models",
                    headers={
                        "x-api-key": self.api_key,
                        "anthropic-version": "2023-06-01"
                    }
                )
                latency = round((time.perf_counter() - t0) * 1000, 1)
                if resp.status_code == 200:
                    return {"connected": True, "latency_ms": latency, "details": "Anthropic API bağlantısı başarılı.", "model": self.model}
                return {"connected": False, "latency_ms": latency, "details": AiPrivacyFilter.scrub_secrets_from_log(f"HTTP {resp.status_code}: {resp.text[:120]}"), "model": self.model}
        except Exception as e:
            return {"connected": False, "latency_ms": 0.0, "details": f"Bağlantı hatası: {AiPrivacyFilter.scrub_secrets_from_log(str(e))}", "model": self.model}

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        context: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> str:
        if not self.api_key:
            raise ValueError("Anthropic API anahtarı eksik.")

        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "Content-Type": "application/json",
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01"
        }
        history = [m for m in (kwargs.get("messages") or []) if m.get("role") in ("user", "assistant")]
        messages = [*history, {"role": "user", "content": user_prompt}]
        body = {
            "model": self.model,
            "system": system_prompt,
            "messages": messages,
            "max_tokens": kwargs.get("max_tokens", 600),
            "temperature": kwargs.get("temperature", 0.3)
        }
        timeout = float(kwargs.get("timeout", 15.0))
        max_retries = int(kwargs.get("max_retries", 2))

        with httpx.Client(timeout=timeout) as client:
            resp = _execute_with_retry(
                lambda: client.post(url, headers=headers, json=body),
                max_retries=max_retries
            )
            try:
                resp.raise_for_status()
            except httpx.HTTPStatusError as he:
                raise RuntimeError(AiPrivacyFilter.scrub_secrets_from_log(str(he))) from he
            data = resp.json()
            return data["content"][0]["text"].strip()

    def get_model_info(self) -> Dict[str, Any]:
        return {
            "provider_id": "ANTHROPIC",
            "display_name": self.display_name,
            "type": "REMOTE_CLOUD",
            "model_name": self.model,
            "requires_api_key": True
        }


class OllamaProvider(BaseAiProvider):
    """Yerel Ollama Çalışma Zamanı Sağlayıcısı (Llama 3.1 / Mistral / Qwen)."""

    def __init__(self, endpoint_url: str = "http://localhost:11434", model: str = "qwen2.5:7b-instruct"):
        super().__init__(provider_id="OLLAMA", display_name="Yerel Ollama (LLM)")
        self.endpoint_url = endpoint_url.rstrip("/")
        self.model = model

    def initialize(self, config: Dict[str, Any]) -> None:
        if "endpoint_url" in config:
            self.endpoint_url = config["endpoint_url"].rstrip("/")
        if "model" in config:
            self.model = config["model"]
        self.is_initialized = True

    def check_connection(self) -> Dict[str, Any]:
        t0 = time.perf_counter()
        try:
            with httpx.Client(timeout=4.0) as client:
                resp = client.get(f"{self.endpoint_url}/api/tags")
                latency = round((time.perf_counter() - t0) * 1000, 1)
                if resp.status_code == 200:
                    models_data = resp.json().get("models", [])
                    available_names = [m.get("name") for m in models_data]
                    model_found = any(self.model in name for name in available_names) if self.model else True
                    status_msg = f"Ollama çalışıyor ({len(models_data)} model mevcut)."
                    if not model_found:
                        status_msg += f" Ancak '{self.model}' modeli yüklü görünmüyor."
                    return {
                        "connected": True,
                        "latency_ms": latency,
                        "details": status_msg,
                        "model": self.model,
                        "available_models": available_names
                    }
                return {"connected": False, "latency_ms": latency, "details": f"HTTP {resp.status_code}", "model": self.model}
        except Exception as e:
            return {"connected": False, "latency_ms": 0.0, "details": f"Ollama servisine ulaşılamadı: {str(e)}", "model": self.model}

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        context: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> str:
        target_url = f"{self.endpoint_url}/v1/chat/completions"
        headers = {"Content-Type": "application/json", "Authorization": "Bearer ollama"}
        history = kwargs.get("messages") or []
        messages = [{"role": "system", "content": system_prompt}, *history, {"role": "user", "content": user_prompt}]
        body = {
            "model": self.model,
            "messages": messages,
            "temperature": kwargs.get("temperature", 0.3),
            "max_tokens": kwargs.get("max_tokens", 600)
        }
        timeout = float(kwargs.get("timeout", 30.0))
        max_retries = int(kwargs.get("max_retries", 0))

        with httpx.Client(timeout=timeout) as client:
            resp = _execute_with_retry(
                lambda: client.post(target_url, headers=headers, json=body),
                max_retries=max_retries
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()

    def get_model_info(self) -> Dict[str, Any]:
        return {
            "provider_id": "OLLAMA",
            "display_name": self.display_name,
            "type": "LOCAL_OFFLINE",
            "model_name": self.model,
            "requires_api_key": False
        }

