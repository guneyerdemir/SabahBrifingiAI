"""
SabahBrifingiAI — Akıllı Veri Tanıma ve Şema Eşleştirme Motoru (Data Recognition Engine)
Dosya başlıklarını, veri tiplerini ve örnek satır değerlerini analiz ederek
güven skoru (Confidence Score) üretir, şema parmak izi ile onaylı profilleri eşleştirir
ve şema değişikliklerini (drift) otomatik tespit eder.
"""

import hashlib
from datetime import datetime, date
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
import pandas as pd
from sqlalchemy.orm import Session

from backend.app.core.security import sanitize_formula_injection
from backend.app.models.settings import MappingProfile
from backend.app.adapters.excel_adapter import SYNONYMS, normalize_text_key, parse_date_value, parse_float_value
from backend.app.adapters.retail_excel_adapter import RETAIL_SYNONYMS, normalize_column_name


def normalize_clean_key(text: str) -> str:
    """Türkçe 'İ' ve 'I' harflerini güvenle normalize eder."""
    if not isinstance(text, str):
        return ""
    text = text.replace("İ", "i").replace("I", "ı").lower().strip()
    replacements = {
        'ı': 'i', 'ğ': 'g', 'ü': 'u', 'ş': 's', 'ö': 'o', 'ç': 'c',
        '(': '', ')': '', '[': '', ']': '',
        ' ': '_', '-': '_', '.': '_', '/': '_'
    }
    for k, v in replacements.items():
        text = text.replace(k, v)
    while '__' in text:
        text = text.replace('__', '_')
    return text.strip('_')


class DataRecognitionEngine:
    """Çok kaynaklı akıllı veri tanıma, doğrulama ve profil hafıza motoru."""

    @staticmethod
    def compute_schema_fingerprint(columns: List[str]) -> str:
        """Sütun isimlerinin sıradan bağımsız alfabetik SHA-256 özetini üretir."""
        norm_sorted = sorted([normalize_clean_key(str(c)) for c in columns if str(c).strip()])
        fingerprint_input = "|".join(norm_sorted)
        return hashlib.sha256(fingerprint_input.encode("utf-8")).hexdigest()

    @staticmethod
    def infer_data_type(sample_values: List[Any]) -> str:
        """Örnek değerler kümesinden kolonun semantik veri tipini çıkarır."""
        valid_vals = [v for v in sample_values if pd.notna(v) and str(v).strip() != ""]
        if not valid_vals:
            return "EMPTY"

        # 1. Tarih Tespiti
        date_success = sum(1 for v in valid_vals if parse_date_value(v) is not None)
        if date_success / len(valid_vals) >= 0.7:
            return "DATE"

        # 2. Sayı / Para / Miktar Tespiti (₺, TL, $, € temizliği ile)
        def can_parse_num(v: Any) -> bool:
            if isinstance(v, (int, float)):
                return True
            s = str(v).strip().lower().replace("₺", "").replace("tl", "").replace("usd", "").replace("eur", "").replace(" ", "")
            if "," in s and "." in s:
                if s.rfind(",") > s.rfind("."):
                    s = s.replace(".", "").replace(",", ".")
                else:
                    s = s.replace(",", "")
            elif "," in s:
                s = s.replace(",", ".")
            try:
                float(s)
                return True
            except ValueError:
                return False

        float_success = sum(1 for v in valid_vals if can_parse_num(v))
        if float_success / len(valid_vals) >= 0.7:
            has_currency = any(any(c in str(v).lower() for c in ["tl", "₺", "usd", "eur"]) for v in valid_vals)
            return "CURRENCY" if has_currency else "NUMERIC"

        # 3. Barkod / Kod Tespiti (Boşluksuz, alfanümerik)
        code_success = sum(1 for v in valid_vals if " " not in str(v).strip() and len(str(v).strip()) >= 3)
        if code_success / len(valid_vals) >= 0.8:
            return "CODE"

        return "TEXT"

    @classmethod
    def match_column(
        cls,
        col_name: str,
        sample_values: List[Any],
        module_hint: str = "AUTO"
    ) -> Tuple[Optional[str], float, str]:
        """
        Tek bir kolon için sözlük ve tip duyarlı eşleştirme önerisi ile güven skoru üretir.
        Döner: (standart_alan, guven_skoru_pct, tespit_edilen_tip)
        """
        norm_name = normalize_clean_key(col_name)
        inferred_type = cls.infer_data_type(sample_values)

        best_field: Optional[str] = None
        best_score: float = 0.0

        # Perakende ve Üretim sözlüklerini birleştir
        dictionaries = []
        if module_hint in ("RETAIL", "AUTO"):
            dictionaries.append(("RETAIL", RETAIL_SYNONYMS))
        if module_hint in ("MANUFACTURING", "AUTO"):
            dictionaries.append(("MFG", SYNONYMS))

        for domain, syn_dict in dictionaries:
            for std_field, synonyms in syn_dict.items():
                norm_syns = [normalize_clean_key(s) for s in synonyms]

                # A. Tam Birebir Eşleşme (98% - 100%)
                if norm_name == std_field or norm_name in norm_syns:
                    score = 98.0
                    # Tip uyumu varsa +2 bonus
                    if (std_field in ["record_date", "expiration_date", "planned_delivery_date"] and inferred_type == "DATE") or \
                       (std_field in ["quantity", "unit_price", "planned_qty", "actual_qty", "turnover", "scrap_qty"] and inferred_type in ("NUMERIC", "CURRENCY")):
                        score = 100.0
                    if score > best_score:
                        best_score = score
                        best_field = std_field

                # B. Kısmi / Alt Dizi Eşleşmesi (80% - 94%)
                elif any(s in norm_name or norm_name in s for s in norm_syns if len(s) >= 4):
                    score = 85.0
                    if inferred_type in ("NUMERIC", "CURRENCY", "DATE"):
                        score = 90.0
                    if score > best_score:
                        best_score = score
                        best_field = std_field

        return best_field, best_score, inferred_type

    @classmethod
    def inspect_file(
        cls,
        file_path: Path,
        db: Optional[Session] = None,
        tenant_id: str = "T-RET"
    ) -> Dict[str, Any]:
        """
        Dosyayı derinlemesine inceler, şema parmak izini hesaplar,
        kayıtlı profil varsa doğrudan eşleştirir veya yeni güven skoru önerir.
        """
        if not file_path.exists():
            raise FileNotFoundError(f"Dosya bulunamadı: {file_path}")

        ext = file_path.suffix.lower()
        if ext in [".xlsx", ".xls"]:
            df = pd.read_excel(file_path, nrows=30)
        elif ext in [".csv", ".txt"]:
            try:
                df = pd.read_csv(file_path, sep=None, engine="python", encoding="utf-8", nrows=30)
            except Exception:
                df = pd.read_csv(file_path, sep=";", encoding="latin1", nrows=30)
        else:
            raise ValueError(f"Desteklenmeyen dosya biçimi: {ext}")

        # Formül temizliği
        for col in df.select_dtypes(include=["object"]).columns:
            df[col] = df[col].apply(lambda x: sanitize_formula_injection(str(x)) if pd.notna(x) else x)

        columns = [str(c).strip() for c in df.columns]
        fingerprint = cls.compute_schema_fingerprint(columns)

        # 1. Kayıtlı Onaylı Profil Arama (Mapping Profile Memory)
        known_profile: Optional[MappingProfile] = None
        if db is not None:
            known_profile = db.query(MappingProfile).filter(
                MappingProfile.tenant_id == tenant_id,
                MappingProfile.schema_fingerprint == fingerprint,
                MappingProfile.is_approved == True
            ).first()

        # 2. Sütun Bazlı Tanıma ve Güven Skoru Analizi
        columns_analysis = []
        retail_signals = 0
        mfg_signals = 0
        total_score = 0.0

        for col in columns:
            samples = df[col].dropna().head(10).tolist()
            matched_field, score, inf_type = cls.match_column(col, samples)

            # Perakende vs Üretim ağırlık tespiti
            if matched_field in ("receipt_no", "barcode", "sku_code", "vat_rate", "unit_price", "discount_amount"):
                retail_signals += 2
            elif matched_field in ("machine_code", "shift", "work_center", "downtime_minutes", "planned_runtime_min"):
                mfg_signals += 2

            columns_analysis.append({
                "original_column": col,
                "suggested_field": matched_field,
                "confidence_score": score,
                "inferred_type": inf_type,
                "status": "AUTO_MATCH" if score >= 95.0 else ("NEEDS_CONFIRMATION" if score >= 75.0 else "MANUAL_REQUIRED"),
                "sample_values": [str(s)[:30] for s in samples[:3]]
            })
            total_score += score

        overall_confidence = round(total_score / len(columns), 1) if columns else 0.0
        detected_module = "RETAIL" if retail_signals >= mfg_signals else "MANUFACTURING"

        # Şema Durum Belirleme
        if known_profile:
            status = "KNOWN_PROFILE_MATCHED"
            overall_confidence = 100.0
            profile_mappings = known_profile.column_mappings
        else:
            if overall_confidence >= 95.0:
                status = "HIGH_CONFIDENCE_AUTO"
            elif overall_confidence >= 75.0:
                status = "CONFIRMATION_REQUIRED"
            else:
                status = "MANUAL_MAPPING_REQUIRED"
            profile_mappings = {c["original_column"]: c["suggested_field"] for c in columns_analysis if c["suggested_field"]}

        # İlk 10 satırı önizleme için al
        preview_rows = df.head(10).to_dict(orient="records")

        return {
            "file_name": file_path.name,
            "schema_fingerprint": fingerprint,
            "detected_module": detected_module,
            "overall_confidence": overall_confidence,
            "status": status,
            "is_known_profile": known_profile is not None,
            "profile_name": known_profile.profile_name if known_profile else None,
            "column_mappings": profile_mappings,
            "columns_analysis": columns_analysis,
            "preview_rows": preview_rows,
            "total_columns": len(columns),
            "matched_columns_count": len([c for c in columns_analysis if c["suggested_field"] is not None])
        }

    @classmethod
    def save_approved_profile(
        cls,
        db: Session,
        tenant_id: str,
        profile_name: str,
        fingerprint: str,
        dataset_type: str,
        column_mappings: Dict[str, str],
        approved_by: str = "admin",
        confidence_score: float = 100.0
    ) -> MappingProfile:
        """Kullanıcının onayladığı eşleştirme şablonunu sisteme kaydeder veya günceller."""
        existing = db.query(MappingProfile).filter(
            MappingProfile.tenant_id == tenant_id,
            MappingProfile.schema_fingerprint == fingerprint
        ).first()

        if existing:
            existing.column_mappings = column_mappings
            existing.is_approved = True
            existing.approved_by = approved_by
            existing.approved_at = datetime.utcnow()
            existing.last_used_at = datetime.utcnow()
            existing.usage_count = (existing.usage_count or 1) + 1
            db.commit()
            return existing

        new_profile = MappingProfile(
            tenant_id=tenant_id,
            profile_name=profile_name,
            schema_fingerprint=fingerprint,
            detected_dataset_type=dataset_type,
            column_mappings=column_mappings,
            confidence_score=confidence_score,
            is_approved=True,
            approved_by=approved_by,
            approved_at=datetime.utcnow(),
            last_used_at=datetime.utcnow(),
            usage_count=1
        )
        db.add(new_profile)
        db.commit()
        return new_profile
