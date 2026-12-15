"""
SabahBrifingiAI Retail Edition — 11 Adımlı Perakende Excel ve CSV İçe Aktarma Adaptörü
Dosya özeti (SHA-256), formül enjeksiyonu koruması, eşanlamlı sütun eşleme,
satır düzeyinde hata ayıklama ve önizleme desteği sağlar.
"""

import hashlib
import os
from pathlib import Path
from decimal import Decimal
from datetime import datetime, date, time, timedelta
from typing import Dict, List, Any, Optional, Tuple
import pandas as pd

from sqlalchemy.orm import Session
from sqlalchemy import func

from backend.app.core.security import sanitize_formula_injection
from backend.app.core.types import UnitConverter, InvalidUnitQuantityError
from backend.app.models.retail import (
    Branch, VatRate, ProductCategory, Product, ProductBatch,
    InventoryMovement, SalesTransaction, SalesItem, SalesItemBatchAllocation,
    SpoilageRecord, AuditLog
)
from backend.app.analytics.retail_kpi_engine import allocate_sales_item_fefo

RETAIL_SYNONYMS = {
    "receipt_no": [
        "fis_no", "belge_no", "fatura_no", "receipt_no", "receipt", "receipt_number",
        "invoice_no", "invoice", "invoice_number", "doc_no", "document_no",
        "fis", "fisno", "fis_numarasi", "belge_numarasi"
    ],
    "record_date": [
        "tarih", "gun", "date", "transaction_date", "sale_date", "doc_date",
        "islem_tarihi", "satis_tarihi", "fis_tarihi", "belge_tarihi"
    ],
    "record_time": ["saat", "time", "zaman", "fis_saati"],
    "barcode": ["barkod", "barcode", "barkod_no", "ean", "ean13", "upc", "gtin", "barkodu", "plu"],
    "sku_code": ["stok_kodu", "urun_kodu", "sku", "sku_code", "product_code", "kod", "malzeme_kodu", "item_code"],
    "product_name": ["urun_adi", "stok_adi", "tanim", "aciklama", "product_name", "product", "item_name", "description"],
    "category": ["kategori", "category", "urun_grubu", "reyon", "grup"],
    "quantity": ["miktar", "adet", "kg", "kilo", "gram", "quantity", "qty", "sold_qty", "satis_miktari", "adet_kg"],
    "unit": ["birim", "unit", "uom", "unit_code", "olcu_birimi", "tur"],
    "unit_price": ["birim_fiyat", "fiyat", "satis_fiyati", "unit_price", "price", "sale_price", "fiyat_kdv_dahil", "liste_fiyati"],
    "discount_amount": ["indirim", "indirim_tutari", "iskonto", "discount", "discount_amount", "indirim_tl"],
    "line_total": ["satir_tutari", "toplam", "tutar", "net_tutar", "line_total", "total", "gross_amount", "satir_toplami"],
    "vat_rate": ["kdv", "kdv_orani", "vat_rate", "vergi", "kdv_yuzde"],
    "payment_method": ["odeme", "odeme_yontemi", "odeme_turu", "payment_method", "kasa_odeme"],
    "cashier": ["kasiyer", "personel", "tezgahtar", "kasiyer_adi", "cashier", "kullanici"]
}

GOODS_RECEIPT_SYNONYMS = {
    "waybill_no": ["irsaliye_no", "belge_no", "waybill_no", "grn_no", "mal_kabul_no", "giris_no"],
    "supplier": ["tedarikci", "supplier", "cari", "firma"],
    "branch_name": ["sube_adi", "sube", "branch", "branch_name", "magaza", "depo"],
    "received_date": ["tarih", "giris_tarihi", "irsaliye_tarihi", "received_date", "date"],
    "barcode": ["barkod", "barcode", "barkod_no", "ean", "ean13"],
    "sku_code": ["stok_kodu", "urun_kodu", "sku", "sku_code", "product_code"],
    "product_name": ["urun_adi", "stok_adi", "product_name", "urun", "malzeme_adi"],
    "category": ["kategori", "category", "urun_grubu", "reyon"],
    "batch_code": ["parti_no", "lot_no", "batch_code", "lot", "parti", "seri_no"],
    "expiration_date": ["skt_tarihi", "skt", "son_kullanma_tarihi", "son_kullanma", "expiration_date", "expiry_date", "miat"],
    "quantity": ["miktar", "giris_miktari", "quantity", "qty", "adet_kg"],
    "unit": ["birim", "unit", "uom"],
    "unit_cost": ["kdv_haric_birim_fiyat", "birim_maliyet", "alis_fiyati", "alis_maliyeti", "unit_cost", "cost", "birim_fiyat"],
}

SPOILAGE_SYNONYMS = {
    "branch_name": ["sube_adi", "sube", "branch", "branch_name", "magaza"],
    "record_date": ["tarih", "fire_tarihi", "date", "record_date"],
    "barcode": ["barkod", "barcode", "barkod_no"],
    "sku_code": ["stok_kodu", "urun_kodu", "sku", "sku_code"],
    "product_name": ["urun_adi", "stok_adi", "product_name", "urun"],
    "quantity": ["fire_miktari", "zayiat_miktari", "miktar", "waste_qty", "spoilage_qty", "quantity"],
    "unit": ["birim", "unit", "uom"],
    "unit_cost": ["birim_maliyet", "maliyet", "unit_cost", "cost"],
    "total_loss": ["toplam_kayip_tl", "toplam_kayip", "fire_tutari", "zayiat_tutari", "total_loss", "loss_amount"],
    "reason": ["fire_nedeni", "neden", "sebep", "reason", "zayiat_nedeni"],
    "notes": ["aciklama", "not", "notes", "detay"],
    "recorded_by": ["kaydeden", "personel", "sorumlu", "recorded_by", "kullanici"],
}


def _clean_code_str(val: Any) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    s = str(val).strip()
    if s.lower() in ("nan", "none", "nat"):
        return ""
    if s.endswith(".0") and s[:-2].isdigit():
        s = s[:-2]
    return s


def normalize_column_name(col: str) -> str:
    """Türkçe büyük/küçük karakterleri (İ/I dahil) ve boşlukları normalleştirerek arama anahtarı üretir."""
    text = str(col).replace("İ", "i").replace("I", "ı").lower().strip()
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


class RetailExcelAdapter:
    @staticmethod
    def calculate_file_hash(file_path: Path) -> str:
        """Dosyanın SHA-256 özetini çıkararak mükerrer yüklemeleri engeller."""
        hasher = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                hasher.update(chunk)
        return hasher.hexdigest()

    @classmethod
    def is_file_already_imported(cls, db: Session, tenant_id: str, file_hash: str) -> Optional[datetime]:
        """Aynı SHA-256 özetli dosyanın bu kiracı için daha önce yüklenip yüklenmediğini döner."""
        if not tenant_id or not file_hash:
            return None
        audit = db.query(AuditLog).filter(
            AuditLog.tenant_id == tenant_id,
            AuditLog.action == "EXCEL_IMPORT",
            AuditLog.entity_id == file_hash[:36]
        ).order_by(AuditLog.timestamp.desc()).first()
        return audit.timestamp if audit else None

    @classmethod
    def parse_and_validate(
        cls,
        file_path: Path,
        custom_column_map: Optional[Dict[str, str]] = None
    ) -> Dict[str, Any]:
        """
        Excel veya CSV dosyasını okur, sütunları eşler (varsa kullanıcı/profil özel eşleşmesiyle),
        doğrular ve kullanıcı onayına sunulacak önizleme sözlüğünü döndürür.
        `custom_column_map`: `{orijinal_sutun_adi: standart_alan}` biçiminde onaylı eşleştirme.
        """
        if not file_path.exists():
            raise FileNotFoundError(f"Dosya bulunamadı: {file_path}")

        file_hash = cls.calculate_file_hash(file_path)
        ext = file_path.suffix.lower()

        # 1. Dosya Okuma (Format ve Kodlama Tespiti)
        df: pd.DataFrame
        if ext in [".xlsx", ".xls"]:
            df = pd.read_excel(file_path)
        elif ext == ".csv":
            try:
                df = pd.read_csv(file_path, sep=None, engine="python", encoding="utf-8-sig")
            except UnicodeDecodeError:
                try:
                    df = pd.read_csv(file_path, sep=None, engine="python", encoding="utf-8")
                except UnicodeDecodeError:
                    df = pd.read_csv(file_path, sep=None, engine="python", encoding="cp1254")  # Windows Türkçe
        else:
            raise ValueError(f"Desteklenmeyen dosya uzantısı: {ext}. Yalnızca .xlsx, .xls ve .csv kabul edilir.")

        # 2. Formül Enjeksiyonu Temizliği
        for col in df.select_dtypes(include=["object", "string"]).columns:
            df[col] = df[col].apply(lambda x: sanitize_formula_injection(str(x)) if pd.notna(x) else x)

        # 3. Sütun Eşleştirme (Önce sözlük, ardından kullanıcı/profil onaylı özel eşleştirme)
        col_map: Dict[str, str] = {}
        df_cols_set = set(df.columns)
        normalized_cols = {normalize_column_name(c): c for c in df.columns}

        for canonical_name, variants in RETAIL_SYNONYMS.items():
            for v in variants:
                norm_v = normalize_column_name(v)
                if norm_v in normalized_cols:
                    col_map[canonical_name] = normalized_cols[norm_v]
                    break

        # Kullanıcı onaylı veya kayıtlı MappingProfile eşleşmelerini uygula (öncelikli)
        if custom_column_map:
            known_canonical = set(RETAIL_SYNONYMS.keys())
            for k, v in custom_column_map.items():
                if not k or not v:
                    continue
                # Format A: {original_column: canonical_field} (DataRecognitionEngine & MappingProfile standardı)
                if v in known_canonical:
                    matched_orig = k if k in df_cols_set else normalized_cols.get(normalize_column_name(k))
                    if matched_orig:
                        col_map[v] = matched_orig
                # Format B: {canonical_field: original_column}
                elif k in known_canonical:
                    matched_orig = v if v in df_cols_set else normalized_cols.get(normalize_column_name(v))
                    if matched_orig:
                        col_map[k] = matched_orig

        # Zorunlu alan kontrolü
        missing_mandatory = []
        for req in ["receipt_no", "quantity", "unit_price"]:
            if req not in col_map:
                missing_mandatory.append(req)

        if missing_mandatory:
            raise ValueError(
                f"Dosyada zorunlu sütunlar eksik: {missing_mandatory}. "
                f"Bulunan eşleşmeler: {list(col_map.keys())}"
            )

        valid_rows = []
        error_rows = []
        receipt_groups: Dict[str, List[Dict[str, Any]]] = {}

        # 4. Satır Düzeyinde Doğrulama
        for idx, row in df.iterrows():
            row_num = idx + 2 # Excel başlığı 1. satır
            try:
                rec_no = str(row[col_map["receipt_no"]]).strip()
                if not rec_no or rec_no.lower() == "nan":
                    error_rows.append({"row": row_num, "error": "Fiş Numarası boş olamaz."})
                    continue

                raw_qty = row[col_map["quantity"]]
                raw_price = row[col_map["unit_price"]]

                if pd.isna(raw_qty) or pd.isna(raw_price):
                    error_rows.append({"row": row_num, "error": "Miktar veya Birim Fiyat boş olamaz."})
                    continue

                from backend.app.adapters.data_recognition_engine import parse_decimal_tr_en
                from backend.app.adapters.excel_adapter import parse_date_value

                qty = parse_decimal_tr_en(raw_qty)
                price = parse_decimal_tr_en(raw_price)
                if qty is None or price is None:
                    error_rows.append({"row": row_num, "error": f"Geçersiz sayısal değer (Miktar={raw_qty}, Fiyat={raw_price})."})
                    continue

                if qty <= Decimal("0.000"):
                    error_rows.append({"row": row_num, "error": f"Miktar pozitif olmalıdır: {qty}"})
                    continue

                raw_unit = str(row.get(col_map.get("unit"), "KG")).strip().upper() if "unit" in col_map else "KG"
                if raw_unit == "NAN":
                    raw_unit = "KG"

                norm_qty, base_unit = UnitConverter.validate_and_normalize(qty, raw_unit)

                raw_disc = row.get(col_map.get("discount_amount"), 0.0) if "discount_amount" in col_map else 0.0
                parsed_disc = parse_decimal_tr_en(raw_disc) if pd.notna(raw_disc) else Decimal("0.00")
                disc = parsed_disc if parsed_disc is not None else Decimal("0.00")

                barcode = _clean_code_str(row.get(col_map.get("barcode"), "")) if "barcode" in col_map else ""
                sku = _clean_code_str(row.get(col_map.get("sku_code"), "")) if "sku_code" in col_map else ""
                p_name = _clean_code_str(row.get(col_map.get("product_name"), "")) if "product_name" in col_map else ""
                cat_name = _clean_code_str(row.get(col_map.get("category"), "")) if "category" in col_map else ""

                if not barcode and not sku and not p_name:
                    error_rows.append({"row": row_num, "error": "Barkod, Stok Kodu veya Ürün Adından en az biri bulunmalıdır."})
                    continue

                raw_date = row.get(col_map.get("record_date")) if "record_date" in col_map else None
                rec_date = date.today()
                if pd.notna(raw_date):
                    parsed_dt = parse_date_value(raw_date)
                    if parsed_dt is not None:
                        rec_date = parsed_dt

                pay_method = str(row.get(col_map.get("payment_method"), "CREDIT_CARD")).strip() if "payment_method" in col_map else "CREDIT_CARD"
                cashier = str(row.get(col_map.get("cashier"), "Kasiyer_1")).strip() if "cashier" in col_map else "Kasiyer_1"

                item_data = {
                    "row_num": row_num,
                    "receipt_no": rec_no,
                    "record_date": rec_date.isoformat(),
                    "barcode": barcode,
                    "sku_code": sku,
                    "product_name": p_name,
                    "category": cat_name,
                    "quantity": norm_qty,
                    "unit": base_unit,
                    "unit_price": price,
                    "discount": disc,
                    "gross_total": UnitConverter.round_currency(norm_qty * price),
                    "net_total": UnitConverter.round_currency((norm_qty * price) - disc),
                    "payment_method": pay_method if pay_method != "nan" else "CREDIT_CARD",
                    "cashier": cashier if cashier != "nan" else "Kasiyer_1"
                }

                valid_rows.append(item_data)
                if rec_no not in receipt_groups:
                    receipt_groups[rec_no] = []
                receipt_groups[rec_no].append(item_data)

            except Exception as e:
                error_rows.append({"row": row_num, "error": str(e)})

        total_turnover = sum((r["net_total"] for r in valid_rows), Decimal("0.00"))

        return {
            "file_name": file_path.name,
            "file_hash": file_hash,
            "total_rows_read": len(df),
            "valid_rows_count": len(valid_rows),
            "error_rows_count": len(error_rows),
            "receipts_count": len(receipt_groups),
            "total_net_turnover": total_turnover,
            "matched_columns": col_map,
            "valid_receipts": receipt_groups,
            "error_rows": error_rows
        }

    @classmethod
    def commit_to_database(
        cls,
        db: Session,
        parsed_preview: Dict[str, Any],
        tenant_id: str,
        branch_id: str,
        imported_by: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Önizlemesi onaylanan geçerli fişleri veritabanına aktarır ve
        her fiş kalemi için FEFO parti tahsisini gerçekleştirir.
        """
        receipts = parsed_preview.get("valid_receipts", {})
        created_transactions = []
        reconciliation_transactions = []
        total_committed_cogs = Decimal("0.00")
        total_unallocated_qty = Decimal("0.000")

        for receipt_no, items in receipts.items():
            # Mükerrer Fiş Kontrolü (kiracı + şube kapsamlı)
            existing_tx = db.query(SalesTransaction).filter(
                SalesTransaction.tenant_id == tenant_id,
                SalesTransaction.branch_id == branch_id,
                SalesTransaction.receipt_no == receipt_no
            ).first()
            if existing_tx:
                continue

            tx_gross = sum((it["gross_total"] for it in items), Decimal("0.00"))
            tx_disc = sum((it["discount"] for it in items), Decimal("0.00"))
            tx_net = tx_gross - tx_disc
            
            # KDV Oranı varsayılan %1
            vat_rate = Decimal("0.0100")
            vat_amount = UnitConverter.round_currency(tx_net * vat_rate)
            tx_net_ex_vat = tx_net - vat_amount

            first_item = items[0]
            tx_date_str = first_item["record_date"]
            tx_time = datetime.strptime(tx_date_str, "%Y-%m-%d")

            tx = SalesTransaction(
                tenant_id=tenant_id,
                branch_id=branch_id,
                receipt_no=receipt_no,
                transaction_uuid=f"excel-{parsed_preview['file_hash'][:8]}-{receipt_no}",
                cashier_id=first_item["cashier"],
                transaction_time=tx_time,
                payment_method=first_item["payment_method"],
                gross_amount=tx_gross,
                discount_amount=tx_disc,
                net_amount_ex_vat=tx_net_ex_vat,
                vat_amount=vat_amount,
                total_cost_amount=Decimal("0.00"),
                status="COMPLETED",
                data_source="EXCEL_IMPORT"
            )
            db.add(tx)
            db.flush()

            tx_total_cogs = Decimal("0.00")
            tx_unallocated_qty = Decimal("0.000")
            tx_unalloc_notes = []

            for it in items:
                # Ürünü Barkod, SKU veya Ad ile bul; temiz veritabanında yoksa otomatik ürün kartı oluştur
                product = cls._resolve_or_create_product(
                    db=db,
                    tenant_id=tenant_id,
                    barcode=it.get("barcode", ""),
                    sku_code=it.get("sku_code", ""),
                    product_name=it.get("product_name", ""),
                    unit=it.get("unit", "KG"),
                    category_name=it.get("category", "")
                )

                sales_item = SalesItem(
                    transaction_id=tx.id,
                    product_id=product.id if product else "unknown",
                    quantity=it["quantity"],
                    unit=it["unit"],
                    unit_price_inc_vat=it["unit_price"],
                    discount_amount=it["discount"],
                    net_amount_ex_vat=it["net_total"],
                    vat_rate=vat_rate,
                    total_cost_amount=Decimal("0.00")
                )
                db.add(sales_item)
                db.flush()

                # FEFO Tahsisi (tenant ve eksik tahsis denetimli)
                if product:
                    allocs, item_cost, unalloc = allocate_sales_item_fefo(
                        db=db,
                        branch_id=branch_id,
                        product_id=product.id,
                        required_qty=it["quantity"],
                        sales_item_id=sales_item.id,
                        event_uuid=tx.transaction_uuid,
                        sales_date=tx.transaction_time.date() if tx.transaction_time else None,
                        tenant_id=tenant_id,
                        unit=it["unit"]
                    )
                    sales_item.total_cost_amount = item_cost
                    tx_total_cogs += item_cost
                    if unalloc > Decimal("0.000"):
                        tx_unallocated_qty += unalloc
                        tx_unalloc_notes.append(f"{product.sku_code}:{unalloc}")
                else:
                    tx_unallocated_qty += it["quantity"]
                    tx_unalloc_notes.append(f"TANIMSIZ_URUN:{it['quantity']}")

            tx.total_cost_amount = tx_total_cogs
            if tx_unallocated_qty > Decimal("0.000"):
                tx.status = "RECONCILIATION_REQ"
                tx.notes = (
                    f"EKSIK_FEFO_TAHSIS: {', '.join(tx_unalloc_notes)} "
                    f"(Maliyet eksik; stok mutabakatı gerekli)"
                )
                reconciliation_transactions.append({
                    "transaction_id": tx.id,
                    "receipt_no": tx.receipt_no,
                    "unallocated_qty": str(tx_unallocated_qty)
                })
                total_unallocated_qty += tx_unallocated_qty

            total_committed_cogs += tx_total_cogs
            created_transactions.append(tx.id)

        # Audit Log
        audit = AuditLog(
            tenant_id=tenant_id,
            branch_id=branch_id,
            user_id=imported_by,
            action="EXCEL_IMPORT",
            entity_type="SALES_BATCH",
            entity_id=parsed_preview["file_hash"][:36],
            reason=(
                f"Excel içe aktarım: {parsed_preview['file_name']}, "
                f"{len(created_transactions)} belge kaydedildi, "
                f"{len(reconciliation_transactions)} belge mutabakata alındı."
            )
        )
        db.add(audit)
        db.commit()

        return {
            "file_name": parsed_preview["file_name"],
            "committed_receipts_count": len(created_transactions),
            "total_cogs": total_committed_cogs,
            "reconciliation_required_count": len(reconciliation_transactions),
            "reconciliation_transactions": reconciliation_transactions,
            "total_unallocated_qty": total_unallocated_qty
        }

    # =========================================================================
    # BELGE TÜRÜ TESPİTİ, MAL KABUL (STOK/SKT), FİRE VE OTOMATİK FEFO MUTABAKAT
    # =========================================================================

    @classmethod
    def _read_dataframe(cls, file_path: Path) -> pd.DataFrame:
        ext = file_path.suffix.lower()
        if ext in [".xlsx", ".xls"]:
            df = pd.read_excel(file_path)
        elif ext == ".csv":
            try:
                df = pd.read_csv(file_path, sep=None, engine="python", encoding="utf-8-sig")
            except UnicodeDecodeError:
                try:
                    df = pd.read_csv(file_path, sep=None, engine="python", encoding="utf-8")
                except UnicodeDecodeError:
                    df = pd.read_csv(file_path, sep=None, engine="python", encoding="cp1254")
        else:
            raise ValueError(f"Desteklenmeyen dosya uzantısı: {ext}")
        for col in df.columns:
            if df[col].dtype == object:
                df[col] = df[col].apply(lambda x: sanitize_formula_injection(x) if isinstance(x, str) else x)
        return df

    @classmethod
    def detect_retail_file_type(cls, file_path: Path) -> str:
        """
        Şarküteri Excel/CSV dosyasının alt türünü sütun başlıklarından otomatik tespit eder:
        - RETAIL_GOODS_RECEIPT (Mal Kabul / İrsaliye / Stok & SKT Girişi)
        - RETAIL_SPOILAGE (Tezgâh Firesi / Zayiat Kaydı)
        - RETAIL_SALES (Günlük Satış Verisi)
        """
        try:
            df = cls._read_dataframe(file_path)
            norm_cols = {normalize_column_name(c) for c in df.columns}
        except Exception:
            return "RETAIL_SALES"

        gr_markers = {"irsaliye_no", "parti_no", "lot_no", "skt_tarihi", "son_kullanma_tarihi", "kdv_haric_birim_fiyat", "tedarikci"}
        sp_markers = {"fire_miktari", "fire_nedeni", "toplam_kayip_tl", "zayiat_miktari", "spoilage_qty", "waste_qty"}

        if len(norm_cols & sp_markers) >= 1:
            return "RETAIL_SPOILAGE"
        if len(norm_cols & gr_markers) >= 2:
            return "RETAIL_GOODS_RECEIPT"
        return "RETAIL_SALES"

    @classmethod
    def _ensure_vat_and_category(
        cls,
        db: Session,
        tenant_id: str,
        category_name: Optional[str] = None
    ) -> Tuple[str, str]:
        vat = db.query(VatRate).filter(VatRate.is_active == True).first()
        if not vat:
            vat = VatRate(name="Temel Gıda (%1)", rate=Decimal("0.0100"), is_active=True)
            db.add(vat)
            db.flush()

        cat_label = (category_name or "").strip() or "Genel Şarküteri"
        cat_code = normalize_column_name(cat_label).upper()[:40] or "GENEL"
        cat = db.query(ProductCategory).filter(
            ProductCategory.tenant_id == tenant_id,
            ProductCategory.code == cat_code
        ).first()
        if not cat:
            cat = db.query(ProductCategory).filter(
                ProductCategory.tenant_id == tenant_id,
                ProductCategory.name.ilike(cat_label)
            ).first()
        if not cat:
            cat = ProductCategory(
                tenant_id=tenant_id,
                code=cat_code,
                name=cat_label
            )
            db.add(cat)
            db.flush()
        return vat.id, cat.id

    @classmethod
    def _resolve_or_create_branch(
        cls,
        db: Session,
        tenant_id: str,
        branch_name: Optional[str],
        fallback_branch_id: Optional[str] = None
    ) -> Branch:
        raw = (branch_name or "").strip()
        if raw:
            norm_target = normalize_column_name(raw)
            existing_branches = db.query(Branch).filter(
                Branch.tenant_id == tenant_id,
                Branch.is_active == True
            ).all()
            for b in existing_branches:
                bn = normalize_column_name(b.name)
                bc = normalize_column_name(b.code)
                if norm_target == bn or norm_target == bc or norm_target in bn or bn in norm_target:
                    return b
            # Yeni şube oluştur
            code_base = normalize_column_name(raw).upper()[:12] or "SUBE"
            code = code_base
            idx = 1
            while db.query(Branch).filter(Branch.tenant_id == tenant_id, Branch.code == code).first():
                idx += 1
                code = f"{code_base[:8]}-{idx}"
            display_name = raw if "şube" in raw.lower() or "sube" in raw.lower() else f"{raw} Şubesi"
            br = Branch(
                tenant_id=tenant_id,
                code=code,
                name=display_name,
                city="İstanbul",
                target_daily_turnover=Decimal("35000.00"),
                is_active=True
            )
            db.add(br)
            db.flush()
            return br

        if fallback_branch_id:
            br = db.query(Branch).filter(Branch.id == fallback_branch_id, Branch.tenant_id == tenant_id).first()
            if br:
                return br

        br = db.query(Branch).filter(Branch.tenant_id == tenant_id, Branch.is_active == True).first()
        if br:
            return br

        br = Branch(
            tenant_id=tenant_id,
            code="MRK-01",
            name="Merkez Şube",
            city="İstanbul",
            target_daily_turnover=Decimal("40000.00"),
            is_active=True
        )
        db.add(br)
        db.flush()
        return br

    @classmethod
    def _resolve_or_create_product(
        cls,
        db: Session,
        tenant_id: str,
        barcode: str = "",
        sku_code: str = "",
        product_name: str = "",
        unit: str = "KG",
        category_name: str = ""
    ) -> Optional[Product]:
        bc = _clean_code_str(barcode)
        sku = _clean_code_str(sku_code)
        pname = _clean_code_str(product_name)

        product = None
        if bc:
            product = db.query(Product).filter(
                Product.tenant_id == tenant_id, Product.barcode == bc
            ).first()
        if not product and sku:
            product = db.query(Product).filter(
                Product.tenant_id == tenant_id, Product.sku_code == sku
            ).first()
        if not product and pname:
            product = db.query(Product).filter(
                Product.tenant_id == tenant_id, Product.name.ilike(pname)
            ).first()
        if not product and pname:
            product = db.query(Product).filter(
                Product.tenant_id == tenant_id, Product.name.ilike(f"%{pname}%")
            ).first()

        if product:
            return product

        if not bc and not sku and not pname:
            return None

        # Otomatik Ürün Kartı Oluştur (Temiz kurulumda ürün kataloğu otomatik oluşur)
        vat_id, cat_id = cls._ensure_vat_and_category(db, tenant_id, category_name)
        seed = bc or sku or pname
        digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:8].upper()

        final_bc = bc or f"AUTO-BC-{digest}"
        final_sku = sku or (f"SKU-{bc}" if bc else f"AUTO-SKU-{digest}")
        final_name = pname or final_sku

        # Benzersizlik çakışması engeli
        while db.query(Product).filter(Product.tenant_id == tenant_id, Product.barcode == final_bc).first():
            final_bc = f"{final_bc[:50]}-{digest[:4]}"
        while db.query(Product).filter(Product.tenant_id == tenant_id, Product.sku_code == final_sku).first():
            final_sku = f"{final_sku[:50]}-{digest[:4]}"

        norm_unit = (unit or "KG").strip().upper()
        if norm_unit not in ("KG", "GR", "ADET", "PAKET", "KOLI"):
            norm_unit = "KG"

        product = Product(
            tenant_id=tenant_id,
            category_id=cat_id,
            vat_rate_id=vat_id,
            barcode=final_bc,
            sku_code=final_sku,
            name=final_name,
            unit=norm_unit,
            is_weighted=(norm_unit in ("KG", "GR")),
            is_active=True
        )
        db.add(product)
        db.flush()
        return product

    @classmethod
    def reconcile_waiting_sales_transactions(
        cls,
        db: Session,
        tenant_id: str,
        branch_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Stok / Mal Kabul girişi sonrasında RECONCILIATION_REQ bekleyen satış belgelerini
        yeni gelen partilerle FEFO üzerinden otomatik eşleştirir.
        Tamamı karşılanan belgeler COMPLETED durumuna yükseltilir.
        """
        q = db.query(SalesTransaction).filter(
            SalesTransaction.tenant_id == tenant_id,
            SalesTransaction.status == "RECONCILIATION_REQ"
        ).order_by(SalesTransaction.transaction_time.asc())
        if branch_id:
            q = q.filter(SalesTransaction.branch_id == branch_id)

        waiting_txs = q.all()
        reconciled_count = 0
        added_total_cogs = Decimal("0.00")

        for tx in waiting_txs:
            tx_still_unalloc = Decimal("0.000")
            tx_new_cogs = Decimal("0.00")

            for item in tx.items:
                if not item.product_id or item.product_id == "unknown":
                    tx_still_unalloc += UnitConverter.to_decimal(item.quantity)
                    continue

                already_alloc = sum(
                    (UnitConverter.to_decimal(a.allocated_quantity) for a in item.batch_allocations),
                    Decimal("0.000")
                )
                remaining_needed = UnitConverter.round_quantity(
                    UnitConverter.to_decimal(item.quantity) - already_alloc
                )
                if remaining_needed <= Decimal("0.000"):
                    continue

                _, item_cost, unalloc = allocate_sales_item_fefo(
                    db=db,
                    branch_id=tx.branch_id,
                    product_id=item.product_id,
                    required_qty=remaining_needed,
                    sales_item_id=item.id,
                    event_uuid=tx.transaction_uuid,
                    sales_date=tx.transaction_time.date() if tx.transaction_time else None,
                    tenant_id=tenant_id,
                    unit=item.unit
                )
                item.total_cost_amount = UnitConverter.round_currency(
                    UnitConverter.to_decimal(item.total_cost_amount) + item_cost
                )
                tx_new_cogs += item_cost
                tx_still_unalloc += unalloc

            tx.total_cost_amount = UnitConverter.round_currency(
                UnitConverter.to_decimal(tx.total_cost_amount) + tx_new_cogs
            )
            added_total_cogs += tx_new_cogs

            if tx_still_unalloc <= Decimal("0.000"):
                tx.status = "COMPLETED"
                tx.notes = "OTOMATIK_FEFO_MUTABAKAT_TAMAMLANDI (Mal kabul / stok girişi ile eşleştirildi)"
                reconciled_count += 1

        db.flush()
        return {
            "reconciled_transactions_count": reconciled_count,
            "remaining_waiting_count": len(waiting_txs) - reconciled_count,
            "added_cogs": UnitConverter.round_currency(added_total_cogs)
        }

    @classmethod
    def _match_synonym_columns(cls, columns: List[str], synonym_dict: Dict[str, List[str]]) -> Dict[str, str]:
        col_map: Dict[str, str] = {}
        for orig_col in columns:
            norm = normalize_column_name(orig_col)
            for std_field, syns in synonym_dict.items():
                if std_field not in col_map and norm in syns:
                    col_map[std_field] = orig_col
                    break
        return col_map

    @classmethod
    def parse_and_commit_goods_receipt(
        cls,
        db: Session,
        file_path: Path,
        tenant_id: str,
        default_branch_id: Optional[str] = None,
        imported_by: Optional[str] = "DesktopUser"
    ) -> Dict[str, Any]:
        """
        Mal Kabul / İrsaliye (Stok & SKT) Excel/CSV dosyasını içeri aktarır:
        - Eksik şube ve ürün kartlarını oluşturur
        - ProductBatch + değişmez GOODS_RECEIPT InventoryMovement kaydı açar
        - Bekleyen RECONCILIATION_REQ satış belgelerini otomatik FEFO ile mutabakata alır.
        """
        from backend.app.adapters.data_recognition_engine import parse_decimal_tr_en, parse_date_value

        file_hash = cls.calculate_file_hash(file_path)
        df = cls._read_dataframe(file_path)
        col_map = cls._match_synonym_columns(list(df.columns), GOODS_RECEIPT_SYNONYMS)

        required = ["quantity", "unit_cost"]
        missing = [r for r in required if r not in col_map]
        if missing:
            raise ValueError(f"Mal Kabul dosyasında zorunlu sütunlar eksik: {missing}. Eşleşenler: {list(col_map.keys())}")

        created_batches = 0
        skipped_batches = 0
        error_rows = 0
        total_stock_value = Decimal("0.00")

        for idx, row in df.iterrows():
            try:
                raw_qty = row.get(col_map["quantity"])
                raw_cost = row.get(col_map["unit_cost"])
                qty = parse_decimal_tr_en(raw_qty)
                cost = parse_decimal_tr_en(raw_cost)
                if qty is None or qty <= Decimal("0") or cost is None or cost < Decimal("0"):
                    error_rows += 1
                    continue

                raw_unit = _clean_code_str(row.get(col_map.get("unit"), "KG")) if "unit" in col_map else "KG"
                if not raw_unit:
                    raw_unit = "KG"
                norm_qty, base_unit = UnitConverter.validate_and_normalize(qty, raw_unit)

                br_name = _clean_code_str(row.get(col_map.get("branch_name"), "")) if "branch_name" in col_map else ""
                branch = cls._resolve_or_create_branch(db, tenant_id, br_name, default_branch_id)

                barcode = _clean_code_str(row.get(col_map.get("barcode"), "")) if "barcode" in col_map else ""
                sku = _clean_code_str(row.get(col_map.get("sku_code"), "")) if "sku_code" in col_map else ""
                pname = _clean_code_str(row.get(col_map.get("product_name"), "")) if "product_name" in col_map else ""
                cat = _clean_code_str(row.get(col_map.get("category"), "")) if "category" in col_map else ""

                product = cls._resolve_or_create_product(
                    db, tenant_id, barcode=barcode, sku_code=sku, product_name=pname, unit=base_unit, category_name=cat
                )
                if not product:
                    error_rows += 1
                    continue

                waybill = _clean_code_str(row.get(col_map.get("waybill_no"), "")) if "waybill_no" in col_map else ""
                batch_code = _clean_code_str(row.get(col_map.get("batch_code"), "")) if "batch_code" in col_map else ""
                if not batch_code:
                    batch_code = f"LOT-{file_hash[:6]}-{idx + 1}"

                rec_date = date.today()
                if "received_date" in col_map and pd.notna(row.get(col_map["received_date"])):
                    parsed_rd = parse_date_value(row.get(col_map["received_date"]))
                    if parsed_rd:
                        rec_date = parsed_rd

                exp_date = rec_date + timedelta(days=30)
                if "expiration_date" in col_map and pd.notna(row.get(col_map["expiration_date"])):
                    parsed_ed = parse_date_value(row.get(col_map["expiration_date"]))
                    if parsed_ed:
                        exp_date = parsed_ed

                existing_batch = db.query(ProductBatch).filter(
                    ProductBatch.tenant_id == tenant_id,
                    ProductBatch.branch_id == branch.id,
                    ProductBatch.product_id == product.id,
                    ProductBatch.batch_code == batch_code
                ).first()
                if existing_batch:
                    skipped_batches += 1
                    continue

                unit_cost = UnitConverter.round_currency(cost)
                line_val = UnitConverter.round_currency(norm_qty * unit_cost)

                batch = ProductBatch(
                    tenant_id=tenant_id,
                    branch_id=branch.id,
                    product_id=product.id,
                    batch_code=batch_code,
                    expiration_date=exp_date,
                    received_date=rec_date,
                    initial_quantity=norm_qty,
                    current_quantity=norm_qty,
                    unit_cost_ex_vat=unit_cost,
                    is_active=True
                )
                db.add(batch)
                db.flush()

                mv = InventoryMovement(
                    tenant_id=tenant_id,
                    branch_id=branch.id,
                    product_id=product.id,
                    batch_id=batch.id,
                    movement_type="GOODS_RECEIPT",
                    quantity_in=norm_qty,
                    quantity_out=Decimal("0.000"),
                    base_unit=base_unit,
                    unit_cost=unit_cost,
                    total_cost=line_val,
                    source_type="GOODS_RECEIPT_EXCEL",
                    source_id=(waybill or file_hash[:16])[:36],
                    created_by=imported_by
                )
                db.add(mv)
                created_batches += 1
                total_stock_value += line_val
            except Exception:
                error_rows += 1

        # Bekleyen satışları yeni gelen stok partileriyle otomatik FEFO mutabakatına al
        recon_res = cls.reconcile_waiting_sales_transactions(db, tenant_id)

        audit = AuditLog(
            tenant_id=tenant_id,
            branch_id=default_branch_id,
            user_id=imported_by,
            action="EXCEL_IMPORT",
            entity_type="GOODS_RECEIPT_BATCH",
            entity_id=file_hash[:36],
            reason=(
                f"Mal Kabul/Stok aktarımı: {file_path.name}, {created_batches} parti eklendi, "
                f"{recon_res['reconciled_transactions_count']} bekleyen satış otomatik FEFO ile mutabakata alındı."
            )
        )
        db.add(audit)
        db.commit()

        return {
            "doc_type": "RETAIL_GOODS_RECEIPT",
            "file_name": file_path.name,
            "created_batches_count": created_batches,
            "skipped_batches_count": skipped_batches,
            "error_rows_count": error_rows,
            "total_stock_value": UnitConverter.round_currency(total_stock_value),
            "reconciled_sales_count": recon_res["reconciled_transactions_count"],
        }

    @classmethod
    def parse_and_commit_spoilage(
        cls,
        db: Session,
        file_path: Path,
        tenant_id: str,
        default_branch_id: Optional[str] = None,
        imported_by: Optional[str] = "DesktopUser"
    ) -> Dict[str, Any]:
        """
        ERP/Excel'den gelen günlük Fire / Zayiat kayıtlarını analiz veritabanına (SpoilageRecord) aktarır.
        """
        from backend.app.adapters.data_recognition_engine import parse_decimal_tr_en, parse_date_value

        file_hash = cls.calculate_file_hash(file_path)
        df = cls._read_dataframe(file_path)
        col_map = cls._match_synonym_columns(list(df.columns), SPOILAGE_SYNONYMS)

        if "quantity" not in col_map:
            raise ValueError(f"Fire dosyasında zorunlu 'fire_miktari / miktar' sütunu eksik. Eşleşenler: {list(col_map.keys())}")

        created_count = 0
        error_rows = 0
        total_loss = Decimal("0.00")

        for _, row in df.iterrows():
            try:
                qty = parse_decimal_tr_en(row.get(col_map["quantity"]))
                if qty is None or qty <= Decimal("0"):
                    error_rows += 1
                    continue

                raw_unit = _clean_code_str(row.get(col_map.get("unit"), "KG")) if "unit" in col_map else "KG"
                norm_qty, base_unit = UnitConverter.validate_and_normalize(qty, raw_unit or "KG")

                br_name = _clean_code_str(row.get(col_map.get("branch_name"), "")) if "branch_name" in col_map else ""
                branch = cls._resolve_or_create_branch(db, tenant_id, br_name, default_branch_id)

                barcode = _clean_code_str(row.get(col_map.get("barcode"), "")) if "barcode" in col_map else ""
                sku = _clean_code_str(row.get(col_map.get("sku_code"), "")) if "sku_code" in col_map else ""
                pname = _clean_code_str(row.get(col_map.get("product_name"), "")) if "product_name" in col_map else ""

                product = cls._resolve_or_create_product(
                    db, tenant_id, barcode=barcode, sku_code=sku, product_name=pname, unit=base_unit
                )
                if not product:
                    error_rows += 1
                    continue

                unit_cost = parse_decimal_tr_en(row.get(col_map["unit_cost"])) if "unit_cost" in col_map else None
                loss_val = parse_decimal_tr_en(row.get(col_map["total_loss"])) if "total_loss" in col_map else None

                if unit_cost is None and loss_val is not None and norm_qty > Decimal("0"):
                    unit_cost = UnitConverter.round_currency(loss_val / norm_qty)
                if unit_cost is None:
                    unit_cost = Decimal("0.00")
                if loss_val is None:
                    loss_val = UnitConverter.round_currency(norm_qty * unit_cost)
                else:
                    loss_val = UnitConverter.round_currency(loss_val)

                rec_dt = datetime.utcnow()
                if "record_date" in col_map and pd.notna(row.get(col_map["record_date"])):
                    parsed_d = parse_date_value(row.get(col_map["record_date"]))
                    if parsed_d:
                        rec_dt = datetime.combine(parsed_d, time(12, 0, 0))

                reason = _clean_code_str(row.get(col_map.get("reason"), "SPOILAGE")) if "reason" in col_map else "SPOILAGE"
                notes = _clean_code_str(row.get(col_map.get("notes"), "")) if "notes" in col_map else ""
                rec_by = _clean_code_str(row.get(col_map.get("recorded_by"), imported_by or "ExcelImport")) if "recorded_by" in col_map else (imported_by or "ExcelImport")

                sp = SpoilageRecord(
                    tenant_id=tenant_id,
                    branch_id=branch.id,
                    product_id=product.id,
                    batch_id=None,
                    recorded_by_user_id=rec_by[:36],
                    quantity=norm_qty,
                    unit_cost=unit_cost,
                    total_loss_amount=loss_val,
                    reason=(reason or "SPOILAGE")[:50],
                    is_prep_loss=False,
                    notes=notes or f"Excel aktarımı: {file_path.name}",
                    created_at=rec_dt
                )
                db.add(sp)
                created_count += 1
                total_loss += loss_val
            except Exception:
                error_rows += 1

        audit = AuditLog(
            tenant_id=tenant_id,
            branch_id=default_branch_id,
            user_id=imported_by,
            action="EXCEL_IMPORT",
            entity_type="SPOILAGE_BATCH",
            entity_id=file_hash[:36],
            reason=f"Fire/Zayiat aktarımı: {file_path.name}, {created_count} kayıt, toplam kayıp {total_loss:,.2f} TL."
        )
        db.add(audit)
        db.commit()

        return {
            "doc_type": "RETAIL_SPOILAGE",
            "file_name": file_path.name,
            "created_spoilage_count": created_count,
            "error_rows_count": error_rows,
            "total_loss_amount": UnitConverter.round_currency(total_loss),
        }

