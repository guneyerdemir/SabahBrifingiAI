"""
SabahBrifingiAI — AI Veri Gizlilik ve Minimizasyon Filtresi (AI Privacy Filter)
Dış AI sağlayıcılarına (OpenAI, Gemini, Anthropic vb.) veri gönderilmeden önce
kişisel verileri (PII), müşteri/çalışan kimliklerini, parolaları ve ham ERP kayıtlarını süzer.
"""

import re
from decimal import Decimal
from typing import Dict, Any, List, Tuple, Optional
from datetime import datetime, date


class AiPrivacyFilter:
    """Yapay zekâ veri minimizasyonu ve sızıntı önleme filtresi (Allowlist + PII/Secret Scrubbing)."""

    # Hassas desenler: e-posta, telefon, kredi kartı, TC kimlik, çıplak API anahtarları ve DB/ERP bağlantı dizeleri
    TCKN_REGEX = re.compile(r"\b[1-9]\d{10}\b")
    PHONE_REGEX = re.compile(r"(?:\b\+?90|\b0|\b)5\d{2}[\s.-]?\d{3}[\s.-]?\d{2}[\s.-]?\d{2}\b")
    EMAIL_REGEX = re.compile(r"\b[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+\b")
    CARD_REGEX = re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b")
    SECRET_KEY_REGEX = re.compile(
        r"(?i)(?:api[_-]?key|secret|password|passwd|pwd|bearer|token|authorization)\s*[:=]\s*['\"]?([a-zA-Z0-9_\-\.]{8,})['\"]?"
    )
    BARE_API_KEY_REGEX = re.compile(
        r"\b(?:sk-ant-[a-zA-Z0-9_\-]{12,}|sk-proj-[a-zA-Z0-9_\-]{12,}|sk-[a-zA-Z0-9_\-]{16,}|AIza[0-9A-Za-z_\-]{20,})\b"
    )
    DB_URI_REGEX = re.compile(
        r"(?i)\b(?:postgresql|postgres|mysql|mssql(?:\+pyodbc)?|oracle|mongodb|redis)://[^\s'\",;]+"
    )
    ODBC_PWD_REGEX = re.compile(r"(?i)(PWD|PASSWORD)\s*=\s*[^;,\s'\"]+")
    ADDRESS_HINT_REGEX = re.compile(r"(?i)(?:açık\s+adres|adres|address)\s*[:=]\s*[^\n;]{5,120}")

    # Ham veya bireysel satır detayları, kimlik/hesap ve ERP bağlantı bilgileri asla dışarı aktarılmaz
    FORBIDDEN_KEYS = {
        "password", "hashed_password", "token", "access_token", "secret", "secret_key",
        "api_key", "openai_api_key", "gemini_api_key", "anthropic_api_key",
        "phone", "customer_phone", "email", "customer_email", "user_email",
        "address", "open_address", "full_address", "tax_number", "tckn", "tc_kimlik", "iban",
        "cashier", "cashier_id", "operator_name", "operator_user_id",
        "employee_name", "staff_name", "customer_name", "username", "user_accounts",
        "credit_card", "connection_string", "dsn", "erp_url", "erp_password", "erp_token",
        "raw_rows", "individual_items", "raw_erp_data"
    }

    # Dışarıya gönderimine izin verilen güvenli agregasyon ve KPI özet alanları (Allowlist)
    ALLOWED_SUMMARY_FIELDS = {
        "report_date", "total_planned_qty", "total_actual_qty", "overall_attainment_pct",
        "overall_scrap_pct", "total_scrap_qty", "total_downtime_min", "overall_oee_pct",
        "availability_pct", "performance_pct", "quality_pct", "gross_turnover",
        "net_sales_ex_vat", "sales_gross_profit", "sales_gross_margin_pct",
        "direct_spoilage_cost", "direct_spoilage_rate_pct", "operational_gross_profit",
        "operational_gross_margin_pct", "receipt_count", "transaction_count",
        "average_basket_size", "average_transaction_amount", "target_turnover",
        "attainment_pct", "critical_alerts_count", "warning_alerts_count",
        "open_actions_count", "top_priorities", "pareto_causes",
        "branch_name", "company_name", "alerts", "title", "severity", "category",
        "priority", "reason", "total_duration_min", "otif_pct",
        "chain_summary", "branches", "missing_branches", "total_branches_count",
        "reported_branches_count", "is_complete_data", "best_branch", "lowest_branch",
        "status", "message", "skt_alerts_count", "prioritized_actions", "problem", "action"
    }

    @classmethod
    def scrub_secrets_from_log(cls, text: str) -> str:
        """Log ve hata mesajlarından API anahtarlarını ve bağlantı şifrelerini temizler."""
        if not text or not isinstance(text, str):
            return str(text) if text is not None else ""
        masked = cls.DB_URI_REGEX.sub("[DB_URI_GİZLENDİ]", text)
        masked = cls.ODBC_PWD_REGEX.sub("PWD=[GİZLENDİ]", masked)
        masked = cls.BARE_API_KEY_REGEX.sub("[API_KEY_GİZLENDİ]", masked)
        masked = cls.SECRET_KEY_REGEX.sub("api_key=[GİZLENDİ]", masked)
        # URL query param ?key=... / &api_key=... temizliği
        masked = re.sub(r"(?i)([?&](?:key|api_key|token|access_token)=)[^&\s]+", r"\1[GİZLENDİ]", masked)
        return masked

    @classmethod
    def sanitize_text(cls, text: str) -> str:
        """Metin içerisindeki telefon, e-posta, TCKN, adres, DB bağlantı dizesi ve anahtar desenlerini maskeler."""
        if not text or not isinstance(text, str):
            return text

        masked = cls.scrub_secrets_from_log(text)
        masked = cls.TCKN_REGEX.sub("[KİMLİK_MASKEYLENDİ]", masked)
        masked = cls.PHONE_REGEX.sub("[TELEFON_MASKEYLENDİ]", masked)
        masked = cls.EMAIL_REGEX.sub("[EPOSTA_MASKEYLENDİ]", masked)
        masked = cls.CARD_REGEX.sub("[KART_MASKEYLENDİ]", masked)
        masked = cls.ADDRESS_HINT_REGEX.sub("Adres: [ADRES_MASKEYLENDİ]", masked)
        return masked

    @classmethod
    def sanitize_messages(cls, messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Geçmiş sohbet mesajlarının tamamını (system/user/assistant) gizlilik filtresinden geçirir."""
        sanitized: List[Dict[str, Any]] = []
        for msg in messages:
            if not isinstance(msg, dict):
                continue
            role = str(msg.get("role", "user")).strip().lower()
            if role not in ("system", "user", "assistant"):
                role = "user"
            content = msg.get("content", "")
            sanitized.append({
                "role": role,
                "content": cls.sanitize_text(str(content))
            })
        return sanitized

    @classmethod
    def filter_payload(
        cls,
        raw_payload: Dict[str, Any],
        anonymize_entities: bool = False
    ) -> Tuple[Dict[str, Any], List[str]]:
        """
        Ham brifing özetini güvenli, minimize edilmiş AI yüküne dönüştürür (Allowlist).
        Decimal değerleri korunur; yasaklı veya izin listesi dışındaki alanlar düşürülür.
        Döner: (temizlenmis_payload, aktarilan_kategoriler)
        """
        clean_payload: Dict[str, Any] = {}
        transferred_categories: List[str] = []
        allowed_lower = {f.lower() for f in cls.ALLOWED_SUMMARY_FIELDS}

        for key, val in raw_payload.items():
            key_l = str(key).lower()
            if key_l in cls.FORBIDDEN_KEYS or key_l not in allowed_lower:
                continue

            # String verilerde maskeleme
            if isinstance(val, str):
                clean_payload[key] = cls.sanitize_text(val)
                transferred_categories.append(key)
            # Sayısal değerler (int, float, bool, Decimal) ve tarihler güvenli KPI olarak alınır
            elif isinstance(val, (int, float, bool, Decimal)) or val is None:
                clean_payload[key] = val
                transferred_categories.append(key)
            elif isinstance(val, (date, datetime)):
                clean_payload[key] = val.isoformat()
                transferred_categories.append(key)
            # Listeler ve sözlükler derinlemesine filtrelenir
            elif isinstance(val, list):
                clean_list = []
                for item in val:
                    if isinstance(item, dict):
                        sub_dict, sub_cat = cls.filter_payload(item, anonymize_entities=anonymize_entities)
                        clean_list.append(sub_dict)
                        transferred_categories.extend(sub_cat)
                    elif isinstance(item, str):
                        clean_list.append(cls.sanitize_text(item))
                    elif isinstance(item, (int, float, bool, Decimal)) or item is None:
                        clean_list.append(item)
                clean_payload[key] = clean_list
                transferred_categories.append(f"{key}_list")
            elif isinstance(val, dict):
                sub_dict, sub_cat = cls.filter_payload(val, anonymize_entities=anonymize_entities)
                clean_payload[key] = sub_dict
                transferred_categories.extend(sub_cat)

        # Şube ve tesis takma adı (Pseudonymization)
        if anonymize_entities:
            if "branch_name" in clean_payload:
                clean_payload["branch_name"] = "Şube_A"
            if "company_name" in clean_payload:
                clean_payload["company_name"] = "İşletme"
            if "best_branch" in clean_payload:
                clean_payload["best_branch"] = "Şube_En_İyi"
            if "lowest_branch" in clean_payload:
                clean_payload["lowest_branch"] = "Şube_Düşük"

        return clean_payload, sorted(set(transferred_categories))
