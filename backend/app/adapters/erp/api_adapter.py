"""
Sabah Brifingi AI — ERP REST API Salt Okunur Adaptörü
Yalnızca HTTP GET isteklerine izin verir; POST/PUT/DELETE/PATCH gibi veri değiştirme
isteklerini kesin olarak reddeder. Kimlik bilgilerini güvenli şekilde maskeler.
"""
import re
import logging
from typing import Dict, Any, Optional
from urllib.parse import urljoin, urlparse

try:
    import requests
except ImportError:
    requests = None

from backend.app.adapters.erp.security import ErpSecurityViolation, mask_headers

logger = logging.getLogger("sabahbrifingi.erp.api_adapter")


class ErpRestApiAdapter:
    """
    ERP sistemleriyle HTTP tabanlı REST API üzerinden haberleşen,
    %100 Salt Okunur (Read-Only) entegrasyon adaptörü.
    """
    def __init__(
        self,
        base_url: str,
        auth_token: Optional[str] = None,
        api_key: Optional[str] = None,
        timeout: int = 15,
        custom_headers: Optional[Dict[str, str]] = None
    ):
        self.base_url = (base_url or "").strip().rstrip("/")
        if not (self.base_url.startswith("http://") or self.base_url.startswith("https://")):
            raise ErpSecurityViolation(
                f"Geçersiz ERP API Base URL: '{self.base_url}'. URL 'http://' veya 'https://' ile başlamalıdır."
            )

        self._auth_token = auth_token
        self._api_key = api_key
        self.timeout = timeout
        self.custom_headers = custom_headers or {}

    def _get_headers(self) -> Dict[str, str]:
        """Talepler için başlıkları (headers) derler."""
        headers = {
            "Accept": "application/json",
            "User-Agent": "SabahBrifingiAI-ERP-ReadOnly-Client/1.0"
        }
        if self._auth_token:
            headers["Authorization"] = f"Bearer {self._auth_token}"
        if self._api_key:
            headers["X-API-KEY"] = self._api_key
        headers.update(self.custom_headers)
        return headers

    def _validate_endpoint(self, endpoint: str) -> str:
        """Endpoint yolunda path traversal (..) saldırılarını engeller."""
        clean_ep = (endpoint or "").strip()
        if ".." in clean_ep or clean_ep.startswith("//"):
            raise ErpSecurityViolation(f"Güvenlik İhlali: Şüpheli endpoint yolu: '{endpoint}'")
        return clean_ep.lstrip("/")

    def get(self, endpoint: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        ERP REST API'den veri çeker (SADECE HTTP GET).
        """
        clean_ep = self._validate_endpoint(endpoint)
        full_url = f"{self.base_url}/{clean_ep}"
        headers = self._get_headers()

        logger.info(
            "ERP REST API GET Çağrısı: %s | Parametreler: %s | Headers: %s",
            full_url,
            params or {},
            mask_headers(headers)
        )

        if requests is None:
            raise RuntimeError("ERP REST API adaptörü için 'requests' kütüphanesi kurulu olmalıdır.")

        try:
            response = requests.get(
                full_url,
                headers=headers,
                params=params,
                timeout=self.timeout
            )
            response.raise_for_status()
            data = response.json()
            return {
                "success": True,
                "status_code": response.status_code,
                "data": data
            }
        except requests.exceptions.Timeout:
            logger.error("ERP REST API Zaman Aşımı (Timeout): %s", full_url)
            raise ErpSecurityViolation(f"ERP API sunucusu {self.timeout} saniye içinde yanıt vermedi (Timeout).")
        except requests.exceptions.HTTPError as he:
            logger.error("ERP REST API HTTP Hatası [%s]: %s", response.status_code, str(he))
            return {
                "success": False,
                "status_code": response.status_code,
                "error": str(he)
            }
        except Exception as e:
            logger.error("ERP REST API Genel Hata: %s", str(e))
            return {
                "success": False,
                "status_code": 500,
                "error": str(e)
            }

    # =========================================================================
    # KESİNLİKLE YASAKLANMIŞ VERİ DEĞİŞTİRME METOTLARI (YAZMA ENGELİ)
    # =========================================================================
    def post(self, *args, **kwargs):
        raise ErpSecurityViolation(
            "Güvenlik İhlali: ERP sistemlerine 'POST' isteği gönderilemez. "
            "SabahBrifingiAI kesinlikle salt okunur (read-only) analiz sistemidir."
        )

    def put(self, *args, **kwargs):
        raise ErpSecurityViolation(
            "Güvenlik İhlali: ERP sistemlerine 'PUT' isteği gönderilemez. "
            "SabahBrifingiAI kesinlikle salt okunur (read-only) analiz sistemidir."
        )

    def patch(self, *args, **kwargs):
        raise ErpSecurityViolation(
            "Güvenlik İhlali: ERP sistemlerine 'PATCH' isteği gönderilemez. "
            "SabahBrifingiAI kesinlikle salt okunur (read-only) analiz sistemidir."
        )

    def delete(self, *args, **kwargs):
        raise ErpSecurityViolation(
            "Güvenlik İhlali: ERP sistemlerine 'DELETE' isteği gönderilemez. "
            "SabahBrifingiAI kesinlikle salt okunur (read-only) analiz sistemidir."
        )

    def __repr__(self) -> str:
        return f"<ErpRestApiAdapter base_url='{self.base_url}' timeout={self.timeout}s (READ_ONLY)>"
