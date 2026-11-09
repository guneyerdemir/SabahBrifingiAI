"""
SabahBrifingiAI Retail Edition — 11 Adımlı Perakende Excel ve CSV İçe Aktarma Adaptörü
Dosya özeti (SHA-256), formül enjeksiyonu koruması, eşanlamlı sütun eşleme,
satır düzeyinde hata ayıklama ve önizleme desteği sağlar.
"""

import hashlib
import os
from pathlib import Path
from decimal import Decimal
from datetime import datetime, date, time
from typing import Dict, List, Any, Optional, Tuple
import pandas as pd

from sqlalchemy.orm import Session
from sqlalchemy import func

from backend.app.core.security import sanitize_formula_injection
from backend.app.core.types import UnitConverter, InvalidUnitQuantityError
from backend.app.models.retail import (
    Product, ProductBatch, SalesTransaction, SalesItem,
    AuditLog
)
from backend.app.analytics.retail_kpi_engine import allocate_sales_item_fefo

RETAIL_SYNONYMS = {
    "receipt_no": ["fis_no", "belge_no", "fatura_no", "receipt_no", "fis", "fisno", "fis_numarasi"],
    "record_date": ["tarih", "gun", "date", "islem_tarihi", "satis_tarihi", "fis_tarihi"],
    "record_time": ["saat", "time", "zaman", "fis_saati"],
    "barcode": ["barkod", "barcode", "barkod_no", "ean", "barkodu", "plu"],
    "sku_code": ["stok_kodu", "urun_kodu", "sku", "kod", "malzeme_kodu", "item_code"],
    "product_name": ["urun_adi", "stok_adi", "tanim", "aciklama", "product_name", "item_name"],
    "quantity": ["miktar", "adet", "kg", "kilo", "gram", "quantity", "satis_miktari", "adet_kg"],
    "unit": ["birim", "unit", "olcu_birimi", "tur"],
    "unit_price": ["birim_fiyat", "fiyat", "satis_fiyati", "unit_price", "fiyat_kdv_dahil", "liste_fiyati"],
    "discount_amount": ["indirim", "indirim_tutari", "iskonto", "discount", "indirim_tl"],
    "line_total": ["satir_tutari", "toplam", "tutar", "net_tutar", "line_total", "satir_toplami"],
    "vat_rate": ["kdv", "kdv_orani", "vat_rate", "vergi", "kdv_yuzde"],
    "payment_method": ["odeme", "odeme_yontemi", "odeme_turu", "payment_method", "kasa_odeme"],
    "cashier": ["kasiyer", "personel", "tezgahtar", "kasiyer_adi", "cashier", "kullanici"]
}


def normalize_column_name(col: str) -> str:
    """Türkçe karakterleri ve boşlukları normalleştirerek arama anahtarı üretir."""
    text = str(col).lower().strip()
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
    def parse_and_validate(cls, file_path: Path) -> Dict[str, Any]:
        """
        Excel veya CSV dosyasını okur, sütunları eşler, doğrular ve
        kullanıcı onayına sunulacak önizleme sözlüğünü döndürür.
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
                df = pd.read_csv(file_path, encoding="utf-8")
            except UnicodeDecodeError:
                try:
                    df = pd.read_csv(file_path, encoding="utf-8-sig")
                except UnicodeDecodeError:
                    df = pd.read_csv(file_path, encoding="cp1254") # Windows Türkçe
        else:
            raise ValueError(f"Desteklenmeyen dosya uzantısı: {ext}. Yalnızca .xlsx, .xls ve .csv kabul edilir.")

        # 2. Formül Enjeksiyonu Temizliği
        for col in df.select_dtypes(include=["object"]).columns:
            df[col] = df[col].apply(lambda x: sanitize_formula_injection(str(x)) if pd.notna(x) else x)

        # 3. Sütun Eşleştirme (Synonyms Dictionary)
        col_map = {}
        normalized_cols = {normalize_column_name(c): c for c in df.columns}

        for canonical_name, variants in RETAIL_SYNONYMS.items():
            for v in variants:
                norm_v = normalize_column_name(v)
                if norm_v in normalized_cols:
                    col_map[canonical_name] = normalized_cols[norm_v]
                    break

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

                qty = Decimal(str(raw_qty))
                price = Decimal(str(raw_price))

                if qty <= Decimal("0.000"):
                    error_rows.append({"row": row_num, "error": f"Miktar pozitif olmalıdır: {qty}"})
                    continue

                raw_unit = str(row.get(col_map.get("unit"), "KG")).strip().upper() if "unit" in col_map else "KG"
                if raw_unit == "NAN":
                    raw_unit = "KG"

                norm_qty, base_unit = UnitConverter.validate_and_normalize(qty, raw_unit)

                raw_disc = row.get(col_map.get("discount_amount"), 0.0) if "discount_amount" in col_map else 0.0
                disc = Decimal(str(raw_disc)) if pd.notna(raw_disc) else Decimal("0.00")

                barcode = str(row.get(col_map.get("barcode"), "")).strip() if "barcode" in col_map else ""
                sku = str(row.get(col_map.get("sku_code"), "")).strip() if "sku_code" in col_map else ""
                p_name = str(row.get(col_map.get("product_name"), "")).strip() if "product_name" in col_map else ""

                if not barcode and not sku and not p_name:
                    error_rows.append({"row": row_num, "error": "Barkod, Stok Kodu veya Ürün Adından en az biri bulunmalıdır."})
                    continue

                raw_date = row.get(col_map.get("record_date")) if "record_date" in col_map else None
                rec_date = date.today()
                if pd.notna(raw_date):
                    if isinstance(raw_date, (datetime, date)):
                        rec_date = raw_date.date() if isinstance(raw_date, datetime) else raw_date
                    else:
                        try:
                            rec_date = datetime.strptime(str(raw_date).split(" ")[0], "%Y-%m-%d").date()
                        except ValueError:
                            pass

                pay_method = str(row.get(col_map.get("payment_method"), "CREDIT_CARD")).strip() if "payment_method" in col_map else "CREDIT_CARD"
                cashier = str(row.get(col_map.get("cashier"), "Kasiyer_1")).strip() if "cashier" in col_map else "Kasiyer_1"

                item_data = {
                    "row_num": row_num,
                    "receipt_no": rec_no,
                    "record_date": rec_date.isoformat(),
                    "barcode": barcode if barcode != "nan" else "",
                    "sku_code": sku if sku != "nan" else "",
                    "product_name": p_name if p_name != "nan" else "",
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
        total_committed_cogs = Decimal("0.00")

        for receipt_no, items in receipts.items():
            # Mükerrer Fiş Kontrolü
            existing_tx = db.query(SalesTransaction).filter(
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

            for it in items:
                # Ürünü Barkod veya SKU ile bul
                product = None
                if it["barcode"]:
                    product = db.query(Product).filter(
                        Product.tenant_id == tenant_id, Product.barcode == it["barcode"]
                    ).first()
                if not product and it["sku_code"]:
                    product = db.query(Product).filter(
                        Product.tenant_id == tenant_id, Product.sku_code == it["sku_code"]
                    ).first()
                if not product and it["product_name"]:
                    product = db.query(Product).filter(
                        Product.tenant_id == tenant_id, Product.name.ilike(f"%{it['product_name']}%")
                    ).first()

                if not product:
                    # Ürün bulunamadıysa ilk mevcut ürünü bağla veya geç
                    product = db.query(Product).filter(Product.tenant_id == tenant_id).first()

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

                # FEFO Tahsisi
                if product:
                    allocs, item_cost, unalloc = allocate_sales_item_fefo(
                        db=db,
                        branch_id=branch_id,
                        product_id=product.id,
                        required_qty=it["quantity"],
                        sales_item_id=sales_item.id,
                        event_uuid=tx.transaction_uuid,
                        sales_date=tx.transaction_time.date() if tx.transaction_time else None
                    )
                    sales_item.total_cost_amount = item_cost
                    tx_total_cogs += item_cost

            tx.total_cost_amount = tx_total_cogs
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
            reason=f"Excel içe aktarım: {parsed_preview['file_name']}, {len(created_transactions)} fiş kaydedildi."
        )
        db.add(audit)
        db.commit()

        return {
            "file_name": parsed_preview["file_name"],
            "committed_receipts_count": len(created_transactions),
            "total_cogs": total_committed_cogs
        }

