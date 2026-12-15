import os
import hashlib
from datetime import datetime, date
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
import pandas as pd
import numpy as np

from backend.app.adapters.base import BaseDataSourceAdapter
from backend.app.core.security import sanitize_formula_injection

SYNONYMS = {
    "record_date": ["tarih", "date", "uretim_tarihi", "gun", "vardiya_tarihi", "kayit_tarihi", "is_emri_tarihi"],
    "shift": ["vardiya", "shift", "posta", "vardiya_no", "calisma_vardiyasi"],
    "work_center": ["hat", "bolum", "uretim_hatti", "line", "work_center", "alan", "departman"],
    "machine_code": ["makine", "tezgah", "makine_kodu", "machine", "machine_code", "cihaz", "istasyon", "kaynak"],
    "product_code": ["urun_kodu", "stok_kodu", "parca_kodu", "product_code", "item_code", "malzeme_kodu"],
    "product_name": ["urun_adi", "stok_adi", "parca_adi", "product_name", "item_name", "malzeme_adi", "aciklama", "tanim"],
    "planned_qty": ["planlanan", "planlanan_adet", "planlanan_uretim", "hedef", "target", "planned_qty", "plan_adet", "hedef_adet"],
    "actual_qty": ["gerceklesen", "gerceklesen_adet", "gerceklesen_uretim", "uretim_miktari", "actual_qty", "biten_adet", "uretim"],
    "good_qty": ["saglam", "saglam_adet", "saglam_urun", "good_qty", "net_uretim", "kabul_adet", "ok_adet"],
    "scrap_qty": ["fire", "fire_adedi", "iskarta", "fire_miktari", "scrap_qty", "hurda", "ret_adet", "hatali_adet"],
    "planned_runtime_min": ["planlanan_sure", "planlanan_calisma_suresi", "hedef_sure", "planned_runtime", "calisma_plani_dk"],
    "actual_runtime_min": ["calisma_suresi", "gercek_calisma_suresi", "calisilan_sure", "actual_runtime", "net_calisma_dk"],
    # Duruş
    "category": ["kategori", "durus_tipi", "durus_turu", "category", "tur", "sinif"],
    "reason": ["durus_nedeni", "neden", "aciklama", "ariza_nedeni", "reason", "durus_sebebi", "hata_tanimi"],
    "duration_min": ["durus_suresi", "sure", "sure_dk", "kayip_sure", "duration_min", "dakika", "duration", "durus_dk"],
    # Sipariş
    "order_no": ["siparis_no", "siparis_numarasi", "order_no", "order_id", "is_emri_no", "talep_no"],
    "customer_name": ["musteri", "musteri_adi", "cari", "cari_adi", "customer", "customer_name", "alici"],
    "order_qty": ["siparis_miktari", "siparis_adedi", "talep_adedi", "order_qty", "siparis_miktar"],
    "delivered_qty": ["sevk_edilen", "sevk_miktari", "sevk_adedi", "teslim_edilen", "delivered_qty", "gonderilen_adet"],
    "planned_delivery_date": ["termin_tarihi", "termin", "planlanan_teslim_tarihi", "teslim_tarihi", "due_date", "delivery_date"],
    "actual_delivery_date": ["gerceklesen_teslim_tarihi", "sevk_tarihi", "irsaliye_tarihi", "actual_delivery_date"]
}

def normalize_text_key(text: str) -> str:
    """Türkçe karakterleri ve boşlukları normalleştirerek arama anahtarı üretir."""
    if not isinstance(text, str):
        return ""
    text = text.lower().strip()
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

def parse_date_value(val: Any) -> Optional[date]:
    """Farklı biçimlerdeki tarihleri güvenle `datetime.date` nesnesine çevirir."""
    if val is None or pd.isna(val) or str(val).strip() == "":
        return None
    if isinstance(val, (datetime, date)):
        return val.date() if isinstance(val, datetime) else val
    if isinstance(val, pd.Timestamp):
        return val.to_pydatetime().date()
    
    val_str = str(val).strip().split(" ")[0] # saat kısmı varsa at
    formats = [
        "%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%Y/%m/%d",
        "%d-%m-%Y", "%m/%d/%Y", "%Y%m%d"
    ]
    for fmt in formats:
        try:
            return datetime.strptime(val_str, fmt).date()
        except ValueError:
            continue
    return None

def parse_float_value(val: Any) -> Optional[float]:
    """Sayısal değerleri virgül/nokta duyarlılığıyla `float`'a çevirir. Boş ise None döner."""
    if val is None or pd.isna(val) or str(val).strip() == "":
        return None
    if isinstance(val, (int, float)):
        return float(val)
    val_str = str(val).strip().replace(" ", "")
    # Para veya adet birimlerini temizle
    for unit in ["tl", "usd", "eur", "adet", "kg", "ton", "mt", "m", "%"]:
        val_str = val_str.lower().replace(unit, "")
    val_str = val_str.strip()
    # 1.250,50 -> 1250.50
    if "," in val_str and "." in val_str:
        if val_str.rfind(",") > val_str.rfind("."):
            val_str = val_str.replace(".", "").replace(",", ".")
        else:
            val_str = val_str.replace(",", "")
    elif "," in val_str:
        val_str = val_str.replace(",", ".")
    try:
        return float(val_str)
    except ValueError:
        return None

class ExcelAdapter(BaseDataSourceAdapter):
    """
    Excel (.xlsx, .xls) ve CSV dosyalarını işleyen,
    akıllı sütun eşleme ve veri doğrulama adaptörü.
    """
    
    def __init__(self, file_path: str):
        self.file_path = Path(file_path)
        if not self.file_path.exists():
            raise FileNotFoundError(f"Dosya bulunamadı: {file_path}")
        self._sha256 = self._compute_hash()
    
    def _compute_hash(self) -> str:
        hasher = hashlib.sha256()
        with open(self.file_path, "rb") as f:
            while chunk := f.read(65536):
                hasher.update(chunk)
        return hasher.hexdigest()
    
    @property
    def file_hash(self) -> str:
        return self._sha256
    
    def _read_dataframe(self, sheet_name: Optional[str] = None) -> pd.DataFrame:
        suffix = self.file_path.suffix.lower()
        if suffix in [".xlsx", ".xls"]:
            return pd.read_excel(self.file_path, sheet_name=sheet_name or 0)
        elif suffix in [".csv", ".txt"]:
            # Noktalı virgül veya virgül ayrımını otomatik tespit et (UTF-8 BOM uyumlu)
            try:
                return pd.read_csv(self.file_path, sep=None, engine="python", encoding="utf-8-sig")
            except Exception:
                try:
                    return pd.read_csv(self.file_path, sep=None, engine="python", encoding="cp1254")
                except Exception:
                    return pd.read_csv(self.file_path, sep=";", encoding="latin1")
        else:
            raise ValueError(f"Desteklenmeyen dosya biçimi: {suffix}")
    
    def inspect(self) -> Dict[str, Any]:
        """
        Dosyayı inceler, olası sütun eşleştirmelerini önerir ve ilk satırları döner.
        """
        suffix = self.file_path.suffix.lower()
        sheets = []
        if suffix in [".xlsx", ".xls"]:
            import openpyxl
            wb = openpyxl.load_workbook(self.file_path, read_only=True)
            sheets = wb.sheetnames
        
        df = self._read_dataframe()
        columns = [str(c).strip() for c in df.columns]
        
        suggested_mappings = {}
        detected_type = "COMBINED"
        
        # Sütunları eşleştir (1. geçiş: tam eşleşme, 2. geçiş: alt dize eşleşmesi)
        prod_matches = 0
        downtime_matches = 0
        order_matches = 0
        used_fields = set()

        for col in columns:
            norm_col = normalize_text_key(col)
            for std_field, synonyms in SYNONYMS.items():
                norm_synonyms = [normalize_text_key(s) for s in synonyms]
                if norm_col in norm_synonyms or std_field == norm_col:
                    suggested_mappings[col] = std_field
                    used_fields.add(std_field)
                    break

        for col in columns:
            if col in suggested_mappings:
                continue
            norm_col = normalize_text_key(col)
            for std_field, synonyms in SYNONYMS.items():
                if std_field in used_fields:
                    continue
                norm_synonyms = [normalize_text_key(s) for s in synonyms]
                if any(s in norm_col for s in norm_synonyms if len(s) >= 4):
                    suggested_mappings[col] = std_field
                    used_fields.add(std_field)
                    break

        for std_field in suggested_mappings.values():
            if std_field in ["planned_qty", "actual_qty", "good_qty", "scrap_qty"]:
                prod_matches += 1
            elif std_field in ["duration_min", "reason"]:
                downtime_matches += 1
            elif std_field in ["order_no", "order_qty", "delivered_qty", "planned_delivery_date"]:
                order_matches += 1
        
        if downtime_matches > 0 and prod_matches == 0:
            detected_type = "DOWNTIME"
        elif order_matches > 0 and prod_matches == 0:
            detected_type = "ORDER"
        elif prod_matches > 0 and downtime_matches == 0 and order_matches == 0:
            detected_type = "PRODUCTION"
        else:
            detected_type = "COMBINED"
        
        # İlk 10 satırı önizleme için al ve formül enjeksiyonuna karşı temizle
        preview_rows = []
        for i, row in df.head(10).iterrows():
            row_dict = {}
            for col in df.columns:
                val = row[col]
                if pd.isna(val):
                    val = None
                elif isinstance(val, (datetime, pd.Timestamp)):
                    val = val.strftime("%Y-%m-%d")
                row_dict[str(col)] = sanitize_formula_injection(val)
            preview_rows.append(row_dict)
        
        return {
            "file_name": self.file_path.name,
            "file_size_bytes": self.file_path.stat().st_size,
            "file_hash": self.file_hash,
            "detected_type": detected_type,
            "detected_sheets": sheets,
            "columns_found": columns,
            "suggested_mappings": suggested_mappings,
            "total_preview_rows": len(df),
            "preview_data": preview_rows
        }

    def extract_and_normalize(self, column_mappings: Dict[str, str], dataset_type: str = "PRODUCTION") -> Dict[str, Any]:
        """
        Kullanıcı veya otomatik eşleştirmeleri kullanarak veriyi normalize eder.
        """
        df = self._read_dataframe()
        # Sütun adlarını temizle
        df.columns = [str(c).strip() for c in df.columns]
        
        records = []
        errors = []
        valid_count = 0
        min_date: Optional[date] = None
        max_date: Optional[date] = None
        
        # Ters haritalama: standart alan -> kaynak sütun
        reverse_map = {std_field: src_col for src_col, std_field in column_mappings.items() if src_col in df.columns}
        
        for idx, row in df.iterrows():
            row_num = idx + 2 # 1-indexed Excel satırı (başlık hariç)
            row_errors = []
            rec_data: Dict[str, Any] = {}
            
            # 1. Tarih Alanı
            date_col = reverse_map.get("record_date") or reverse_map.get("planned_delivery_date")
            parsed_date = None
            if date_col:
                raw_d = row.get(date_col)
                parsed_date = parse_date_value(raw_d)
                if raw_d is not None and not pd.isna(raw_d) and parsed_date is None:
                    row_errors.append(f"Geçersiz tarih formatı: '{raw_d}'")
            rec_data["record_date"] = parsed_date
            if parsed_date:
                if min_date is None or parsed_date < min_date:
                    min_date = parsed_date
                if max_date is None or parsed_date > max_date:
                    max_date = parsed_date
            
            # 2. Makine Kodu
            mach_col = reverse_map.get("machine_code")
            if mach_col:
                m_val = row.get(mach_col)
                rec_data["machine_code"] = sanitize_formula_injection(str(m_val).strip()) if not pd.isna(m_val) else "TANIMSIZ_MAKINE"
            else:
                rec_data["machine_code"] = "GENEL_HAT"
            
            # 3. Vardiya
            shift_col = reverse_map.get("shift")
            if shift_col and not pd.isna(row.get(shift_col)):
                rec_data["shift"] = sanitize_formula_injection(str(row.get(shift_col)).strip())
            else:
                rec_data["shift"] = "Vardiya 1"
            
            # 4. Ürün Kodu ve Adı
            pcode_col = reverse_map.get("product_code")
            pname_col = reverse_map.get("product_name")
            rec_data["product_code"] = sanitize_formula_injection(str(row.get(pcode_col)).strip()) if pcode_col and not pd.isna(row.get(pcode_col)) else None
            rec_data["product_name"] = sanitize_formula_injection(str(row.get(pname_col)).strip()) if pname_col and not pd.isna(row.get(pname_col)) else None
            
            # 5. Sayısal Üretim Değerleri
            for field in ["planned_qty", "actual_qty", "good_qty", "scrap_qty", "planned_runtime_min", "actual_runtime_min", "duration_min", "order_qty", "delivered_qty"]:
                col = reverse_map.get(field)
                if col:
                    raw_val = row.get(col)
                    val = parse_float_value(raw_val)
                    if raw_val is not None and not pd.isna(raw_val) and val is None:
                        row_errors.append(f"'{col}' sütununda sayısal olmayan değer: '{raw_val}'")
                    elif val is not None and val < 0:
                        row_errors.append(f"'{col}' sütununda negatif değer olamaz: {val}")
                    rec_data[field] = val
                else:
                    rec_data[field] = None
            
            # 6. Duruş Sebebi ve Kategorisi
            reason_col = reverse_map.get("reason")
            cat_col = reverse_map.get("category")
            if reason_col and not pd.isna(row.get(reason_col)):
                rec_data["reason"] = sanitize_formula_injection(str(row.get(reason_col)).strip())
            else:
                rec_data["reason"] = "Belirtilmemiş Duruş"
            if cat_col and not pd.isna(row.get(cat_col)):
                rec_data["category"] = sanitize_formula_injection(str(row.get(cat_col)).strip().upper())
            else:
                rec_data["category"] = "UNPLANNED"
            
            # 7. Sipariş Alanları
            ord_col = reverse_map.get("order_no")
            cust_col = reverse_map.get("customer_name")
            rec_data["order_no"] = sanitize_formula_injection(str(row.get(ord_col)).strip()) if ord_col and not pd.isna(row.get(ord_col)) else None
            rec_data["customer_name"] = sanitize_formula_injection(str(row.get(cust_col)).strip()) if cust_col and not pd.isna(row.get(cust_col)) else None
            
            p_deliv_col = reverse_map.get("planned_delivery_date")
            if p_deliv_col:
                rec_data["planned_delivery_date"] = parse_date_value(row.get(p_deliv_col))
            a_deliv_col = reverse_map.get("actual_delivery_date")
            if a_deliv_col:
                rec_data["actual_delivery_date"] = parse_date_value(row.get(a_deliv_col))
            
            # Doğrulama Mantığı
            # Eğer gerçekleşen üretim ve fire var ama sağlam ürün yoksa: sağlam = gerçekleşen - fire
            act_q = rec_data.get("actual_qty")
            scr_q = rec_data.get("scrap_qty")
            good_q = rec_data.get("good_qty")
            
            if act_q is not None and scr_q is not None and good_q is None:
                rec_data["good_qty"] = max(0.0, act_q - scr_q)
            elif good_q is not None and scr_q is not None and act_q is None:
                rec_data["actual_qty"] = good_q + scr_q
            
            # Mantık Kontrolü: Fire adedi gerçekleşen toplam üretimden büyük olamaz
            if act_q is not None and scr_q is not None and scr_q > act_q:
                row_errors.append(f"Fire adedi ({scr_q}) toplam üretim adedinden ({act_q}) büyük olamaz.")
            
            if row_errors:
                errors.append({
                    "row_number": row_num,
                    "errors": row_errors,
                    "raw_data": {str(k): str(v) for k, v in row.to_dict().items() if not pd.isna(v)}
                })
            else:
                valid_count += 1
                rec_data["row_number"] = row_num
                records.append(rec_data)
        
        return {
            "file_hash": self.file_hash,
            "total_rows": len(df),
            "valid_rows": valid_count,
            "error_rows": len(errors),
            "errors": errors[:50], # İlk 50 hata detayı
            "records": records,
            "period_start": min_date,
            "period_end": max_date
        }
