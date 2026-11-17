"""
SabahBrifingiAI — AI Veri Gizlilik ve Minimizasyon Filtresi (AI Privacy Filter)
Dış AI sağlayıcılarına (OpenAI, Gemini, Anthropic vb.) veri gönderilmeden önce
kişisel verileri (PII), müşteri/çalışan kimliklerini, parolaları ve ham ERP kayıtlarını süzer.
"""

import re
from typing import Dict, Any, List, Tuple
from datetime import datetime


class AiPrivacyFilter:
    """Yapay zekâ veri minimizasyonu ve sızıntı önleme filtresi."""

    # Hassas desenler: e-posta, telefon, kredi kartı, TC kimlik / vergi no
    TCKN_REGEX = re.compile(r"\b[1-9]\d{10}\b")
    PHONE_REGEX = re.compile(r"(?:\b\+?90|\b0|\b)5\d{2}[\s.-]?\d{3}[\s.-]?\d{2}[\s.-]?\d{2}\b")
    EMAIL_REGEX = re.compile(r"\b[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+\b")
    CARD_REGEX = re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b")
    SECRET_KEY_REGEX = re.compile(r"(?i)(?:api[_-]?key|secret|password|bearer|token)\s*[:=]\s*['\"]?([a-zA-Z0-9_\-\.]{12,})['\"]?")

    # Ham veya bireysel satır detayları asla dışarı aktarılmaz
    FORBIDDEN_KEYS = {
        "password", "hashed_password", "token", "secret", "secret_key",
        "api_key", "phone", "email", "address", "tax_number", "cashier",
        "operator_name", "operator_user_id", "customer_name", "credit_card",
        "raw_rows", "individual_items"
    }

    # Dışarıya gönderimine izin verilen güvenli agregasyon alanları
    ALLOWED_SUMMARY_FIELDS = {
        "report_date", "total_planned_qty", "total_actual_qty", "overall_attainment_pct",
        "overall_scrap_pct", "total_scrap_qty", "total_downtime_min", "overall_oee_pct",
        "availability_pct", "performance_pct", "quality_pct", "gross_turnover",
        "net_sales_ex_vat", "sales_gross_profit", "sales_gross_margin_pct",
        "direct_spoilage_cost", "direct_spoilage_rate_pct", "operational_gross_profit",
        "operational_gross_margin_pct", "receipt_count", "average_basket_size",
        "critical_alerts_count", "top_priorities", "pareto_causes",
        "branch_name", "company_name", "alerts", "title"
    }

    @classmethod
    def sanitize_text(cls, text: str) -> str:
        """Metin içerisindeki telefon, e-posta, TCKN ve anahtar desenlerini maskeler."""
        if not text or not isinstance(text, str):
            return text

        masked = cls.TCKN_REGEX.sub("[KİMLİK_MASKEYLENDİ]", text)
        masked = cls.PHONE_REGEX.sub("[TELEFON_MASKEYLENDİ]", masked)
        masked = cls.EMAIL_REGEX.sub("[EPOSTA_MASKEYLENDİ]", masked)
        masked = cls.CARD_REGEX.sub("[KART_MASKEYLENDİ]", masked)
        masked = cls.SECRET_KEY_REGEX.sub("api_key=[GİZLENDİ]", masked)
        return masked

    @classmethod
    def filter_payload(
        cls,
        raw_payload: Dict[str, Any],
        anonymize_entities: bool = False
    ) -> Tuple[Dict[str, Any], List[str]]:
        """
        Ham brifing özetini güvenli, minimize edilmiş AI yüküne dönüştürür.
        Döner: (temizlenmis_payload, aktarilan_kategoriler)
        """
        clean_payload: Dict[str, Any] = {}
        transferred_categories: List[str] = []

        for key, val in raw_payload.items():
            if key.lower() in cls.FORBIDDEN_KEYS or key.lower() not in {f.lower() for f in cls.ALLOWED_SUMMARY_FIELDS}:
                continue

            # String verilerde maskeleme
            if isinstance(val, str):
                clean_payload[key] = cls.sanitize_text(val)
                transferred_categories.append(key)
            # Sayısal değerler doğrudan güvenli KPI olarak alınır
            elif isinstance(val, (int, float, bool)) or val is None:
                clean_payload[key] = val
                transferred_categories.append(key)
            # Listeler ve sözlükler derinlemesine filtrelenir
            elif isinstance(val, list):
                clean_list = []
                for item in val:
                    if isinstance(item, dict):
                        sub_dict, sub_cat = cls.filter_payload(item, anonymize_entities=anonymize_entities)
                        clean_list.append(sub_dict)
                    elif isinstance(item, str):
                        clean_list.append(cls.sanitize_text(item))
                    else:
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

        return clean_payload, list(set(transferred_categories))
