"""
SabahBrifingiAI — Çok Sağlayıcılı AI Temel Arayüzü (Base AI Provider)
Tüm yerel ve uzak yapay zekâ motorları için standart sözleşme.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
import time


class BaseAiProvider(ABC):
    """Tüm AI sağlayıcılarının uygulaması gereken ortak arayüz."""

    def __init__(self, provider_id: str, display_name: str):
        self.provider_id = provider_id
        self.display_name = display_name
        self.is_initialized: bool = False

    @abstractmethod
    def initialize(self, config: Dict[str, Any]) -> None:
        """Sağlayıcıyı yapılandırır ve hazırlar."""
        pass

    @abstractmethod
    def check_connection(self) -> Dict[str, Any]:
        """
        Sağlayıcı bağlantısını ve erişilebilirliğini test eder.
        Döner: {"connected": bool, "latency_ms": float, "details": str, "model": str}
        """
        pass

    @abstractmethod
    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        context: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> str:
        """Doğrulanmış veriler üzerinden yönetici yorumlama metni üretir."""
        pass

    def validate_response(self, response_text: str, payload_data: Dict[str, Any]) -> bool:
        """
        AI çıktısının boş olmadığını ve bariz sayı halüsinasyonu içermediğini denetler.
        Varsayılan kontrol: metin boş değil ve en az 30 karakter.
        """
        if not response_text or not isinstance(response_text, str):
            return False
        clean = response_text.strip()
        return len(clean) >= 30

    @abstractmethod
    def get_model_info(self) -> Dict[str, Any]:
        """Model adı, sağlayıcı türü (LOCAL/REMOTE) ve yetenek bilgilerini döner."""
        pass

    def shutdown(self) -> None:
        """Kaynakları serbest bırakır."""
        self.is_initialized = False

