"""
SabahBrifingiAI — Akıllı Veri Tanıma ve Şema Eşleştirme Motoru (Data Recognition Engine)
Dosya başlıklarını, veri tiplerini ve örnek satır değerlerini analiz ederek
güven skoru (Confidence Score) üretir, şema parmak izi ile onaylı profilleri eşleştirir
ve şema değişikliklerini (drift) otomatik tespit eder.
"""

import csv
import hashlib
from decimal import Decimal, InvalidOperation
from datetime import datetime, date
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
import pandas as pd
from sqlalchemy.orm import Session

from backend.app.core.security import sanitize_formula_injection
from backend.app.core.types import UnitConverter
from backend.app.models.settings import MappingProfile
from backend.app.adapters.excel_adapter import SYNONYMS, normalize_text_key, parse_date_value, parse_float_value
from backend.app.adapters.retail_excel_adapter import RETAIL_SYNONYMS, normalize_column_name

# İngilizce + Türkçe ek kanonik eşanlamlılar (mevcut sözlükleri genişletir, bozmaz)
EXTRA_EN_TR_SYNONYMS: Dict[str, List[str]] = {
    "record_date": ["date", "transaction_date", "sale_date", "doc_date", "islem_tarihi", "satis_tarihi", "tarih"],
    "receipt_no": ["receipt", "receipt_no", "receipt_number", "invoice_no", "doc_no", "document_no", "fis_no", "belge_no"],
    "barcode": ["barcode", "ean", "ean13", "upc", "gtin", "barkod"],
    "sku_code": ["sku", "sku_code", "item_code", "product_code", "stok_kodu", "urun_kodu"],
    "product_name": ["product", "product_name", "item_name", "description", "urun_adi", "stok_adi"],
    "quantity": ["qty", "quantity", "amount_qty", "sold_qty", "miktar", "satis_miktari"],
    "unit": ["unit", "uom", "unit_code", "birim", "olcu_birimi"],
    "unit_price": ["price", "unit_price", "sale_price", "birim_fiyat", "fiyat"],
    "line_total": ["total", "line_total", "gross_amount", "net_sales_amount", "satir_tutari", "toplam_tutar"],
    "discount_amount": ["discount", "discount_amount", "iskonto", "indirim"],
    "machine_code": ["machine", "machine_code", "machine_id", "equipment", "makine", "makine_kodu"],
    "planned_qty": ["planned", "planned_qty", "target_qty", "planlanan", "planlanan_miktar"],
    "actual_qty": ["actual", "actual_qty", "produced_qty", "gerceklesen", "uretim_miktari"],
    "scrap_qty": ["scrap", "scrap_qty", "defect_qty", "waste_qty", "fire", "fire_miktari"],
    "shift": ["shift", "shift_code", "vardiya", "vardiya_kodu"],
}

REQUIRED_FIELDS_BY_MODULE: Dict[str, List[str]] = {
    "RETAIL": ["receipt_no", "quantity", "unit_price"],
    "MANUFACTURING": ["machine_code", "actual_qty"],
}

NUMERIC_CANONICAL_FIELDS = {
    "quantity", "unit_price", "line_total", "discount_amount", "vat_rate",
    "planned_qty", "actual_qty", "good_qty", "scrap_qty",
    "planned_runtime_min", "actual_runtime_min", "duration_min", "order_qty", "delivered_qty"
}
DATE_CANONICAL_FIELDS = {"record_date", "expiration_date", "planned_delivery_date", "actual_delivery_date"}


def parse_decimal_tr_en(value: Any) -> Optional[Decimal]:
    """Türkçe (1.250,50) ve İngilizce (1,250.50 / 1250.50) sayıları Decimal'e dönüştürür."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value))

    s = str(value).strip()
    if not s or s.lower() in ("nan", "none", "null", "-"):
        return None

    for sym in ("₺", "TL", "tl", "USD", "usd", "EUR", "eur", "$", "€", "%"):
        s = s.replace(sym, "")
    s = s.replace(" ", "")

    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            # TR: 1.250,50 -> 1250.50
            s = s.replace(".", "").replace(",", ".")
        else:
            # EN: 1,250.50 -> 1250.50
            s = s.replace(",", "")
    elif "," in s:
        # Tek virgül varsa ondalık ayraç kabul et (12,50 -> 12.50), birden fazla varsa binlik
        if s.count(",") == 1:
            s = s.replace(",", ".")
        else:
            s = s.replace(",", "")

    try:
        return Decimal(s)
    except (InvalidOperation, ValueError):
        return None


def _detect_raw_duplicate_headers(file_path: Path, ext: str, sep_hint: Optional[str] = None) -> List[str]:
    """Pandas otomatik '.1' eklemeden önce ham dosyadaki aynı isimli (mükerrer) sütunları tespit eder."""
    raw_headers: List[str] = []
    if ext in (".csv", ".txt"):
        raw_line = None
        for enc in ("utf-8-sig", "utf-8", "cp1254", "latin1"):
            try:
                with open(file_path, "r", encoding=enc) as f:
                    raw_line = f.readline().strip()
                break
            except UnicodeDecodeError:
                continue
        if raw_line:
            delim = sep_hint
            if not delim:
                counts = {d: raw_line.count(d) for d in (";", ",", "\t", "|")}
                delim = max(counts, key=counts.get)
                if counts[delim] == 0:
                    delim = ","
            raw_headers = [h.strip() for h in next(csv.reader([raw_line], delimiter=delim))]
    elif ext in (".xlsx", ".xls"):
        try:
            header_df = pd.read_excel(file_path, header=None, nrows=1)
            if not header_df.empty:
                raw_headers = [str(v).strip() for v in header_df.iloc[0].tolist() if pd.notna(v)]
        except Exception:
            raw_headers = []

    seen = set()
    duplicates: List[str] = []
    for h in raw_headers:
        key = normalize_clean_key(h)
        if not key:
            continue
        if key in seen and h not in duplicates:
            duplicates.append(h)
        seen.add(key)
    return duplicates


def _read_tabular_file(file_path: Path, nrows: Optional[int] = None) -> Tuple[pd.DataFrame, Optional[str]]:
    """Excel veya farklı ayraçlı (;, ,, tab, |) CSV dosyalarını güvenle okur."""
    ext = file_path.suffix.lower()
    if ext in (".xlsx", ".xls"):
        return pd.read_excel(file_path, nrows=nrows), None
    if ext in (".csv", ".txt"):
        last_err = None
        for enc in ("utf-8-sig", "utf-8", "cp1254", "latin1"):
            try:
                with open(file_path, "r", encoding=enc) as f:
                    sample_line = f.readline()
                counts = {d: sample_line.count(d) for d in (";", ",", "\t", "|")}
                best_sep = max(counts, key=counts.get)
                sep = best_sep if counts[best_sep] > 0 else ","
                df = pd.read_csv(file_path, sep=sep, encoding=enc, nrows=nrows)
                return df, sep
            except Exception as e:
                last_err = e
                continue
        raise ValueError(f"CSV dosyası okunamadı: {last_err}")
    raise ValueError(f"Desteklenmeyen dosya biçimi: {ext}")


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

        # Perakende, Üretim ve İngilizce/Türkçe genişletilmiş sözlükleri birleştir
        dictionaries = []
        if module_hint in ("RETAIL", "AUTO"):
            dictionaries.append(("RETAIL", RETAIL_SYNONYMS))
        if module_hint in ("MANUFACTURING", "AUTO"):
            dictionaries.append(("MFG", SYNONYMS))
        dictionaries.append(("COMMON_EN_TR", EXTRA_EN_TR_SYNONYMS))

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
        tenant_id: Optional[str] = "T-RET"
    ) -> Dict[str, Any]:
        """
        Dosyayı derinlemesine inceler, şema parmak izini hesaplar,
        mükerrer/eksik/fazla sütunları tespit eder, kayıtlı profil varsa eşleştirir
        ve belirsiz alanları otomatik kabul etmeden kullanıcı onayına sunar.
        """
        file_path = Path(file_path)
        if not file_path.exists():
            raise FileNotFoundError(f"Dosya bulunamadı: {file_path}")

        ext = file_path.suffix.lower()
        df, detected_sep = _read_tabular_file(file_path, nrows=30)
        duplicate_columns = _detect_raw_duplicate_headers(file_path, ext, sep_hint=detected_sep)

        # Dosya SHA-256 özeti (kaynak izlenebilirliği)
        file_hash = hashlib.sha256(file_path.read_bytes()).hexdigest()

        # Formül temizliği (Pandas 2 & 3 uyumlu)
        for col in df.select_dtypes(include=["object", "string"]).columns:
            df[col] = df[col].apply(lambda x: sanitize_formula_injection(str(x)) if pd.notna(x) else x)

        columns = [str(c).strip() for c in df.columns]
        fingerprint = cls.compute_schema_fingerprint(columns)

        # 1. Kayıtlı Onaylı Profil Arama (Mapping Profile Memory)
        known_profile: Optional[MappingProfile] = None
        if db is not None and tenant_id:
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
        extra_unmapped_columns: List[str] = []
        ambiguous_columns: List[str] = []

        for col in columns:
            samples = df[col].dropna().head(10).tolist()
            matched_field, score, inf_type = cls.match_column(col, samples)

            # Perakende vs Üretim ağırlık tespiti
            if matched_field in ("receipt_no", "barcode", "sku_code", "vat_rate", "unit_price", "discount_amount"):
                retail_signals += 2
            elif matched_field in ("machine_code", "shift", "work_center", "downtime_minutes", "planned_runtime_min", "planned_qty", "actual_qty"):
                mfg_signals += 2

            col_status = "AUTO_MATCH" if score >= 95.0 else ("NEEDS_CONFIRMATION" if score >= 75.0 else "MANUAL_REQUIRED")
            if matched_field is None:
                extra_unmapped_columns.append(col)
            elif col_status != "AUTO_MATCH":
                ambiguous_columns.append(col)

            columns_analysis.append({
                "original_column": col,
                "suggested_field": matched_field,
                "confidence_score": score,
                "inferred_type": inf_type,
                "status": col_status,
                "auto_accepted": (score >= 95.0 and matched_field is not None),
                "sample_values": [str(s)[:30] for s in samples[:3]]
            })
            total_score += score

        overall_confidence = round(total_score / len(columns), 1) if columns else 0.0
        detected_module = "RETAIL" if retail_signals >= mfg_signals else "MANUFACTURING"

        # Eksik zorunlu alan kontrolü
        matched_field_set = {c["suggested_field"] for c in columns_analysis if c["suggested_field"]}
        required_fields = REQUIRED_FIELDS_BY_MODULE.get(detected_module, [])
        missing_required_fields = [f for f in required_fields if f not in matched_field_set]

        # Belirsiz eşleştirmeler otomatik kabul edilmez (yalnızca >=95% oto-eşleşir)
        auto_accepted_mappings = {
            c["original_column"]: c["suggested_field"]
            for c in columns_analysis
            if c["suggested_field"] and c["confidence_score"] >= 95.0
        }

        # Şema Durum Belirleme
        if known_profile and not duplicate_columns:
            status = "KNOWN_PROFILE_MATCHED"
            overall_confidence = 100.0
            profile_mappings = known_profile.column_mappings
            requires_user_approval = False
        else:
            if duplicate_columns or missing_required_fields or ambiguous_columns:
                status = "MANUAL_MAPPING_REQUIRED" if (duplicate_columns or missing_required_fields or overall_confidence < 75.0) else "CONFIRMATION_REQUIRED"
                requires_user_approval = True
            elif overall_confidence >= 95.0:
                status = "HIGH_CONFIDENCE_AUTO"
                requires_user_approval = True  # İlk kez görülen şablonda kullanıcı onayı alınır
            elif overall_confidence >= 75.0:
                status = "CONFIRMATION_REQUIRED"
                requires_user_approval = True
            else:
                status = "MANUAL_MAPPING_REQUIRED"
                requires_user_approval = True
            profile_mappings = {c["original_column"]: c["suggested_field"] for c in columns_analysis if c["suggested_field"]}

        # İlk 10 satırı önizleme için al
        preview_rows = df.head(10).to_dict(orient="records")

        return {
            "file_name": file_path.name,
            "file_hash": file_hash,
            "detected_separator": detected_sep,
            "schema_fingerprint": fingerprint,
            "detected_module": detected_module,
            "overall_confidence": overall_confidence,
            "status": status,
            "requires_user_approval": requires_user_approval,
            "is_known_profile": known_profile is not None,
            "profile_name": known_profile.profile_name if known_profile else None,
            "column_mappings": profile_mappings,
            "auto_accepted_mappings": auto_accepted_mappings,
            "duplicate_columns": duplicate_columns,
            "missing_required_fields": missing_required_fields,
            "extra_columns": extra_unmapped_columns,
            "ambiguous_columns": ambiguous_columns,
            "columns_analysis": columns_analysis,
            "preview_rows": preview_rows,
            "total_columns": len(columns),
            "matched_columns_count": len([c for c in columns_analysis if c["suggested_field"] is not None])
        }

    @classmethod
    def transform_to_canonical(
        cls,
        file_path: Path,
        column_mappings: Dict[str, str],
        module: str = "RETAIL",
        user_approved: bool = False,
        db: Optional[Session] = None,
        tenant_id: Optional[str] = None,
        approved_by: str = "admin"
    ) -> Dict[str, Any]:
        """
        Kullanıcı onayından sonra dosyadaki TÜM satırları doğrular ve kanonik veri modeline dönüştürür.
        - `user_approved=False` ise eşleştirme reddedilir ve dönüşüm yapılmaz.
        - Hatalı / bozuk / yanlış tipli satırlar ayrı `error_rows_report` listesinde raporlanır.
        - Kaynak dosya hash'i ve aktarım geçmişi opsiyonel olarak AuditLog'a yazılır.
        """
        file_path = Path(file_path)
        if not file_path.exists():
            raise FileNotFoundError(f"Dosya bulunamadı: {file_path}")

        file_hash = hashlib.sha256(file_path.read_bytes()).hexdigest()

        if not user_approved:
            return {
                "status": "REJECTED_BY_USER",
                "file_name": file_path.name,
                "file_hash": file_hash,
                "module": module,
                "total_rows": 0,
                "valid_rows": 0,
                "error_rows": 0,
                "canonical_records": [],
                "error_rows_report": [],
                "message": "Eşleştirme kullanıcı tarafından onaylanmadığı için aktarım iptal edildi."
            }

        df, detected_sep = _read_tabular_file(file_path, nrows=None)
        duplicate_columns = _detect_raw_duplicate_headers(file_path, file_path.suffix.lower(), sep_hint=detected_sep)

        for col in df.select_dtypes(include=["object", "string"]).columns:
            df[col] = df[col].apply(lambda x: sanitize_formula_injection(str(x)) if pd.notna(x) else x)

        # Zorunlu alan kontrolü
        mapped_targets = set(column_mappings.values())
        required_fields = REQUIRED_FIELDS_BY_MODULE.get(module.upper(), [])
        missing_required = [f for f in required_fields if f not in mapped_targets]
        if missing_required:
            return {
                "status": "MISSING_REQUIRED_COLUMNS",
                "file_name": file_path.name,
                "file_hash": file_hash,
                "module": module,
                "missing_required_fields": missing_required,
                "duplicate_columns": duplicate_columns,
                "total_rows": len(df),
                "valid_rows": 0,
                "error_rows": len(df),
                "canonical_records": [],
                "error_rows_report": [{"row_index": 0, "error": f"Eksik zorunlu sütunlar: {missing_required}"}]
            }

        canonical_records: List[Dict[str, Any]] = []
        error_rows_report: List[Dict[str, Any]] = []

        for idx, row in df.iterrows():
            row_num = int(idx) + 2  # Excel başlık satırı = 1
            rec: Dict[str, Any] = {}
            row_errors: List[str] = []

            for orig_col, target_field in column_mappings.items():
                if orig_col not in df.columns:
                    continue
                raw_val = row[orig_col]
                is_empty = pd.isna(raw_val) or str(raw_val).strip() == ""

                if target_field in DATE_CANONICAL_FIELDS:
                    if is_empty:
                        rec[target_field] = None
                    else:
                        parsed_dt = parse_date_value(raw_val)
                        if parsed_dt is None:
                            row_errors.append(f"'{orig_col}' ({target_field}) geçersiz tarih: '{raw_val}'")
                        else:
                            rec[target_field] = parsed_dt.isoformat()
                elif target_field in NUMERIC_CANONICAL_FIELDS:
                    if is_empty:
                        if target_field in required_fields:
                            row_errors.append(f"Zorunlu sayısal alan '{orig_col}' ({target_field}) boş.")
                        else:
                            rec[target_field] = None
                    else:
                        parsed_num = parse_decimal_tr_en(raw_val)
                        if parsed_num is None:
                            row_errors.append(f"'{orig_col}' ({target_field}) geçersiz sayı: '{raw_val}'")
                        elif parsed_num < Decimal("0") and target_field in ("quantity", "unit_price", "planned_qty", "actual_qty", "scrap_qty"):
                            row_errors.append(f"'{orig_col}' ({target_field}) negatif olamaz: '{raw_val}'")
                        else:
                            rec[target_field] = parsed_num
                else:
                    if is_empty:
                        if target_field in required_fields:
                            row_errors.append(f"Zorunlu alan '{orig_col}' ({target_field}) boş.")
                        else:
                            rec[target_field] = None
                    else:
                        rec[target_field] = str(raw_val).strip()

            if row_errors:
                error_rows_report.append({
                    "row_index": row_num,
                    "errors": row_errors,
                    "raw_row": {str(k): (None if pd.isna(v) else str(v)) for k, v in row.to_dict().items()}
                })
            else:
                canonical_records.append(rec)

        result_status = "PROCESSED" if not error_rows_report else ("PARTIAL" if canonical_records else "FAILED")

        # İsteğe bağlı: Aktarım geçmişini AuditLog'a yaz
        if db is not None and tenant_id:
            try:
                from backend.app.models.retail import AuditLog
                audit = AuditLog(
                    tenant_id=tenant_id,
                    user_id=approved_by,
                    action="CANONICAL_IMPORT",
                    entity_type=f"DATA_RECOGNITION_{module.upper()}",
                    entity_id=file_hash[:36],
                    reason=(
                        f"Dosya: {file_path.name} | Durum: {result_status} | "
                        f"Geçerli: {len(canonical_records)}, Hatalı: {len(error_rows_report)}"
                    )
                )
                db.add(audit)
                db.commit()
            except Exception:
                db.rollback()

        return {
            "status": result_status,
            "file_name": file_path.name,
            "file_hash": file_hash,
            "module": module,
            "duplicate_columns": duplicate_columns,
            "total_rows": len(df),
            "valid_rows": len(canonical_records),
            "error_rows": len(error_rows_report),
            "canonical_records": canonical_records,
            "error_rows_report": error_rows_report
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
