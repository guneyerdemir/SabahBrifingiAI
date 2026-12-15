"""
Sabah Brifingi AI — ERP REST API Salt Okunur Adaptörü
Yalnızca HTTP GET isteklerine izin verir; POST/PUT/DELETE/PATCH gibi veri değiştirme
isteklerini kesin olarak reddeder. Kimlik bilgilerini güvenli şekilde maskeler.
"""
import re
import time
import uuid
import json
import hashlib
import logging
from datetime import datetime
from typing import Dict, Any, Optional, List, Set, Iterable
from urllib.parse import urljoin, urlparse

import httpx

from backend.app.adapters.erp.security import ErpSecurityViolation, mask_headers, mask_connection_string

logger = logging.getLogger("sabahbrifingi.erp.api_adapter")


class ErpRestApiAdapter:
    """
    ERP sistemleriyle HTTP tabanlı REST API üzerinden haberleşen,
    %100 Salt Okunur (Read-Only) entegrasyon adaptörü.
    - Yalnızca HTTP GET isteklerine izin verir (POST/PUT/DELETE/PATCH yasaktır).
    - Timeout, kontrollü retry/backoff, tenant/şube kapsam doğrulaması, idempotency,
      hatalı kayıt karantinası ve senkronizasyon geçmişi sağlar.
    """
    def __init__(
        self,
        base_url: str,
        auth_token: Optional[str] = None,
        api_key: Optional[str] = None,
        timeout: int = 15,
        max_retries: int = 2,
        backoff_base: float = 0.2,
        tenant_id: Optional[str] = None,
        branch_id: Optional[str] = None,
        custom_headers: Optional[Dict[str, str]] = None
    ):
        self.base_url = (base_url or "").strip().rstrip("/")
        if not (self.base_url.startswith("http://") or self.base_url.startswith("https://")):
            raise ErpSecurityViolation(
                f"Geçersiz ERP API Base URL: '{self.base_url}'. URL 'http://' veya 'https://' ile başlamalıdır."
            )

        self._auth_token = auth_token
        self._api_key = api_key
        self.timeout = max(1, int(timeout))
        self.max_retries = max(0, int(max_retries))
        self.backoff_base = max(0.0, float(backoff_base))
        self.tenant_id = tenant_id
        self.branch_id = branch_id
        self.custom_headers = custom_headers or {}

        # Idempotency & senkronizasyon geçmişi (bellek içi / izlenebilir)
        self._processed_record_keys: Set[str] = set()
        self._sync_history: List[Dict[str, Any]] = []
        self._last_connection_status: Optional[Dict[str, Any]] = None

    def __repr__(self) -> str:
        """Kimlik bilgilerini (token/api_key) asla nesne temsiline yansıtmaz."""
        return (
            f"ErpRestApiAdapter(base_url='{mask_connection_string(self.base_url)}', "
            f"tenant_id='{self.tenant_id}', branch_id='{self.branch_id}', read_only=True)"
        )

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

    def _scrub_error(self, message: str) -> str:
        scrubbed = mask_connection_string(str(message))
        for secret in (self._auth_token, self._api_key):
            if secret:
                scrubbed = scrubbed.replace(secret, "****")
        return scrubbed

    def get(self, endpoint: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        ERP REST API'den veri çeker (SADECE HTTP GET).
        Geçici zaman aşımı, bağlantı hatası veya HTTP 429/5xx durumlarında kontrollü retry uygular.
        """
        clean_ep = self._validate_endpoint(endpoint)
        full_url = f"{self.base_url}/{clean_ep}"
        headers = self._get_headers()

        logger.info(
            "ERP REST API GET Çağrısı: %s | Parametreler: %s | Headers: %s",
            mask_connection_string(full_url),
            params or {},
            mask_headers(headers)
        )

        attempts = self.max_retries + 1
        last_timeout_err: Optional[Exception] = None

        for attempt in range(attempts):
            try:
                response = httpx.get(
                    full_url,
                    headers=headers,
                    params=params,
                    timeout=self.timeout
                )
                if response.status_code in (429, 500, 502, 503, 504) and attempt < attempts - 1:
                    logger.warning(
                        "ERP REST API geçici HTTP %s (%s), yeniden deneniyor (%d/%d)...",
                        response.status_code, clean_ep, attempt + 1, self.max_retries
                    )
                    if self.backoff_base > 0:
                        time.sleep(self.backoff_base * (2 ** attempt))
                    continue

                response.raise_for_status()
                data = response.json()
                return {
                    "success": True,
                    "status_code": response.status_code,
                    "attempts": attempt + 1,
                    "data": data
                }
            except httpx.TimeoutException as te:
                last_timeout_err = te
                if attempt < attempts - 1:
                    logger.warning("ERP REST API Timeout (%s), yeniden deneniyor (%d/%d)...", clean_ep, attempt + 1, self.max_retries)
                    if self.backoff_base > 0:
                        time.sleep(self.backoff_base * (2 ** attempt))
                    continue
                logger.error("ERP REST API Zaman Aşımı (Timeout): %s", mask_connection_string(full_url))
                raise ErpSecurityViolation(f"ERP API sunucusu {self.timeout} saniye içinde yanıt vermedi (Timeout).") from te
            except httpx.ConnectError as ce:
                if attempt < attempts - 1:
                    if self.backoff_base > 0:
                        time.sleep(self.backoff_base * (2 ** attempt))
                    continue
                safe_err = self._scrub_error(str(ce))
                logger.error("ERP REST API Bağlantı Hatası: %s", safe_err)
                return {
                    "success": False,
                    "status_code": 503,
                    "attempts": attempt + 1,
                    "error": safe_err
                }
            except httpx.HTTPStatusError as he:
                safe_err = self._scrub_error(str(he))
                logger.error("ERP REST API HTTP Hatası [%s]: %s", response.status_code, safe_err)
                return {
                    "success": False,
                    "status_code": response.status_code,
                    "attempts": attempt + 1,
                    "error": safe_err
                }
            except Exception as e:
                safe_err = self._scrub_error(str(e))
                logger.error("ERP REST API Genel Hata: %s", safe_err)
                return {
                    "success": False,
                    "status_code": 500,
                    "attempts": attempt + 1,
                    "error": safe_err
                }

        raise ErpSecurityViolation(f"ERP API zaman aşımı: {self._scrub_error(str(last_timeout_err))}")

    def test_connection(self, health_endpoint: str = "health") -> Dict[str, Any]:
        """ERP REST API erişilebilirliğini ve salt okunur durumunu raporlar."""
        t0 = time.perf_counter()
        try:
            res = self.get(health_endpoint)
            latency_ms = round((time.perf_counter() - t0) * 1000, 1)
            status_report = {
                "connected": bool(res.get("success")),
                "status_code": res.get("status_code", 500),
                "latency_ms": latency_ms,
                "read_only_enforced": True,
                "tenant_id": self.tenant_id,
                "branch_id": self.branch_id,
                "checked_at": datetime.utcnow().isoformat(),
                "message": "ERP REST API salt okunur bağlantısı başarılı." if res.get("success") else res.get("error", "Bağlantı başarısız.")
            }
        except Exception as exc:
            latency_ms = round((time.perf_counter() - t0) * 1000, 1)
            status_report = {
                "connected": False,
                "status_code": 504,
                "latency_ms": latency_ms,
                "read_only_enforced": True,
                "tenant_id": self.tenant_id,
                "branch_id": self.branch_id,
                "checked_at": datetime.utcnow().isoformat(),
                "message": self._scrub_error(str(exc))
            }
        self._last_connection_status = status_report
        return status_report

    def get_connection_status(self) -> Dict[str, Any]:
        """Son ERP bağlantı durum özetini döner."""
        if self._last_connection_status is not None:
            return dict(self._last_connection_status)
        return {
            "connected": False,
            "read_only_enforced": True,
            "tenant_id": self.tenant_id,
            "branch_id": self.branch_id,
            "message": "Henüz bağlantı testi yapılmadı."
        }

    def fetch_and_validate_records(
        self,
        endpoint: str,
        required_fields: Iterable[str],
        id_field: str = "id",
        params: Optional[Dict[str, Any]] = None,
        expected_tenant_id: Optional[str] = None,
        expected_branch_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        ERP API'den salt okunur kayıt çeker; tenant/şube uyumu, zorunlu alan doğrulaması,
        mükerrer kayıt (idempotency) engeli ve hatalı kayıt karantinası uygular.
        """
        sync_id = f"ERP-SYNC-{uuid.uuid4().hex[:10]}"
        eff_tenant = expected_tenant_id or self.tenant_id
        eff_branch = expected_branch_id or self.branch_id
        req_fields = list(required_fields)

        res = self.get(endpoint, params=params)
        if not res.get("success"):
            entry = {
                "sync_id": sync_id,
                "endpoint": endpoint,
                "tenant_id": eff_tenant,
                "branch_id": eff_branch,
                "status": "FAILED",
                "error": res.get("error"),
                "valid_count": 0,
                "duplicate_count": 0,
                "quarantined_count": 0,
                "synced_at": datetime.utcnow().isoformat()
            }
            self._sync_history.append(entry)
            return {**entry, "valid_records": [], "quarantined_records": []}

        raw_data = res.get("data")
        if isinstance(raw_data, dict):
            records = raw_data.get("items") or raw_data.get("records") or raw_data.get("data") or []
        elif isinstance(raw_data, list):
            records = raw_data
        else:
            records = []

        valid_records: List[Dict[str, Any]] = []
        quarantined_records: List[Dict[str, Any]] = []
        duplicate_count = 0

        for idx, rec in enumerate(records):
            if not isinstance(rec, dict):
                quarantined_records.append({"index": idx, "reason": "Kayıt sözlük (JSON object) biçiminde değil.", "raw": rec})
                continue

            # Tenant / şube çapraz doğrulaması
            rec_tenant = rec.get("tenant_id")
            rec_branch = rec.get("branch_id")
            if eff_tenant and rec_tenant and str(rec_tenant) != str(eff_tenant):
                quarantined_records.append({
                    "index": idx,
                    "reason": f"Tenant uyuşmazlığı: beklenen={eff_tenant}, gelen={rec_tenant}",
                    "raw": rec
                })
                continue
            if eff_branch and rec_branch and str(rec_branch) != str(eff_branch):
                quarantined_records.append({
                    "index": idx,
                    "reason": f"Şube uyuşmazlığı: beklenen={eff_branch}, gelen={rec_branch}",
                    "raw": rec
                })
                continue

            # Zorunlu alan kontrolü
            missing = [f for f in req_fields if rec.get(f) is None or str(rec.get(f)).strip() == ""]
            if missing:
                quarantined_records.append({
                    "index": idx,
                    "reason": f"Eksik zorunlu alanlar: {missing}",
                    "raw": rec
                })
                continue

            # Idempotency anahtarı (tekrarlanan kayıt engeli)
            if rec.get(id_field) is not None:
                idem_key = f"{endpoint}:{eff_tenant or '*'}:{eff_branch or '*'}:{rec[id_field]}"
            else:
                canonical_json = json.dumps(rec, sort_keys=True, default=str)
                idem_key = f"{endpoint}:{hashlib.sha256(canonical_json.encode('utf-8')).hexdigest()}"

            if idem_key in self._processed_record_keys:
                duplicate_count += 1
                continue

            self._processed_record_keys.add(idem_key)
            valid_records.append(rec)

        sync_status = "SUCCESS" if not quarantined_records else ("PARTIAL" if valid_records else "QUARANTINED_ALL")
        history_entry = {
            "sync_id": sync_id,
            "endpoint": endpoint,
            "tenant_id": eff_tenant,
            "branch_id": eff_branch,
            "status": sync_status,
            "valid_count": len(valid_records),
            "duplicate_count": duplicate_count,
            "quarantined_count": len(quarantined_records),
            "synced_at": datetime.utcnow().isoformat()
        }
        self._sync_history.append(history_entry)

        return {
            **history_entry,
            "valid_records": valid_records,
            "quarantined_records": quarantined_records
        }

    def get_sync_history(self) -> List[Dict[str, Any]]:
        """ERP veri senkronizasyon geçmişini döner."""
        return list(self._sync_history)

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
