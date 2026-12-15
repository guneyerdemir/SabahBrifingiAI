"""
SabahBrifingiAI — Akıllı Veri Tanıma, Güven Skoru ve Şema Hafızası Testleri
"""

import pytest
from pathlib import Path
from decimal import Decimal
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.models.base import Base
from backend.app.models.settings import MappingProfile
from backend.app.adapters.data_recognition_engine import DataRecognitionEngine


@pytest.fixture
def memory_db():
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    yield db
    db.close()
    engine.dispose()


def test_schema_fingerprint_order_independence():
    """Farklı sütun sıralamalarının aynı şema parmak izini ürettiğini doğrular."""
    cols1 = ["Tarih", "Fiş No", "Barkod", "Miktar", "Birim Fiyat", "Satır Tutarı"]
    cols2 = ["Miktar", "Tarih", "Satır Tutarı", "Barkod", "Fiş No", "Birim Fiyat"]

    fp1 = DataRecognitionEngine.compute_schema_fingerprint(cols1)
    fp2 = DataRecognitionEngine.compute_schema_fingerprint(cols2)

    assert fp1 == fp2
    assert len(fp1) == 64  # SHA-256


def test_infer_data_type():
    """Örnek değerlerden veri tiplerinin doğru çıkarıldığını doğrular."""
    # Tarih
    dates = ["2026-11-08", "09.11.2026", "10/11/2026"]
    assert DataRecognitionEngine.infer_data_type(dates) == "DATE"

    # Para
    currencies = ["1.250,50 TL", "₺340,00", "85.00TL"]
    assert DataRecognitionEngine.infer_data_type(currencies) == "CURRENCY"

    # Sayı
    numerics = ["45.5", "120", "0.85"]
    assert DataRecognitionEngine.infer_data_type(numerics) == "NUMERIC"

    # Kod / Barkod
    codes = ["8690504123456", "STK-9901", "PRD_002"]
    assert DataRecognitionEngine.infer_data_type(codes) == "CODE"

    # Metin
    texts = ["Eski Kaşar Peyniri 500g", "Tam Yağlı Beyaz Peynir", "Kavurma Dilimli"]
    assert DataRecognitionEngine.infer_data_type(texts) == "TEXT"


def test_column_matching_and_confidence():
    """Sütun isimleri ve tiplerinin güven skorlarını doğrular."""
    # Tam eşleşme + tip uyumu -> 100%
    field, score, t = DataRecognitionEngine.match_column("Fiş No", ["F-1001", "F-1002"])
    assert field == "receipt_no"
    assert score >= 98.0

    field, score, t = DataRecognitionEngine.match_column("Miktar (KG)", [12.5, 8.0, 5.2])
    assert field == "quantity"
    assert score >= 90.0

    field, score, t = DataRecognitionEngine.match_column("İşlem Tarihi", ["2026-11-08"])
    assert field == "record_date"
    assert score == 100.0


def test_profile_memory_and_schema_drift(memory_db, tmp_path):
    """Onaylanmış şablonun kaydedilmesini ve yeni dosyada otomatik tanınmasını doğrular."""
    csv_file = tmp_path / "daily_retail_sales.csv"
    csv_file.write_text(
        "fis_no,tarih,barkod,miktar,birim_fiyat\n"
        "F-001,2026-11-08,8690001,2.5,120.00\n"
        "F-002,2026-11-08,8690002,1.0,240.00\n",
        encoding="utf-8"
    )

    # 1. İlk İnceleme (Henüz Kayıtlı Profil Yok)
    res1 = DataRecognitionEngine.inspect_file(csv_file, db=memory_db, tenant_id="T-RET")
    assert res1["status"] in ("HIGH_CONFIDENCE_AUTO", "CONFIRMATION_REQUIRED")
    assert res1["is_known_profile"] is False
    assert res1["detected_module"] == "RETAIL"

    fp = res1["schema_fingerprint"]

    # 2. Kullanıcı Onayı ve Profil Kaydı
    approved_profile = DataRecognitionEngine.save_approved_profile(
        db=memory_db,
        tenant_id="T-RET",
        profile_name="Standart_Kasa_Raporu",
        fingerprint=fp,
        dataset_type="RETAIL_SALES",
        column_mappings=res1["column_mappings"],
        approved_by="kullanici_1"
    )
    assert approved_profile.id is not None
    assert approved_profile.schema_fingerprint == fp

    # 3. Aynı Yapıdaki Yeni Dosyanın İncelenmesi (Artık Tanınan Profil)
    res2 = DataRecognitionEngine.inspect_file(csv_file, db=memory_db, tenant_id="T-RET")
    assert res2["is_known_profile"] is True
    assert res2["status"] == "KNOWN_PROFILE_MATCHED"
    assert res2["overall_confidence"] == 100.0
    assert res2["profile_name"] == "Standart_Kasa_Raporu"

    # 4. Şema Değişikliği (Drift) Testi: Yeni kolon eklendiğinde parmak izi değişir
    drifted_csv = tmp_path / "daily_sales_altered.csv"
    drifted_csv.write_text(
        "fis_no,tarih,barkod,miktar,birim_fiyat,yeni_eklenen_kolon\n"
        "F-001,2026-11-08,8690001,2.5,120.00,X\n",
        encoding="utf-8"
    )
    res_drift = DataRecognitionEngine.inspect_file(drifted_csv, db=memory_db, tenant_id="T-RET")
    assert res_drift["schema_fingerprint"] != fp
    assert res_drift["is_known_profile"] is False


def test_turkish_and_english_excel_files(tmp_path):
    """Türkçe ve İngilizce Excel (.xlsx) dosyalarının otomatik tanınması ve kanonik dönüşümü."""
    import pandas as pd

    tr_xlsx = tmp_path / "turkce_satis.xlsx"
    pd.DataFrame([
        {"Tarih": "15.11.2026", "Fiş No": "TR-100", "Barkod": "86901001", "Miktar": "1,50", "Birim Fiyat": "1.250,50 TL"},
        {"Tarih": "16/11/2026", "Fiş No": "TR-101", "Barkod": "86901002", "Miktar": "2,25", "Birim Fiyat": "340,00 TL"},
    ]).to_excel(tr_xlsx, index=False)

    res_tr = DataRecognitionEngine.inspect_file(tr_xlsx)
    assert res_tr["detected_module"] == "RETAIL"
    assert res_tr["missing_required_fields"] == []
    assert "file_hash" in res_tr and len(res_tr["file_hash"]) == 64

    en_xlsx = tmp_path / "english_sales.xlsx"
    pd.DataFrame([
        {"Date": "2026-11-15", "Invoice No": "EN-200", "SKU": "SKU-01", "Quantity": "3.5", "Unit Price": "1,250.75"},
        {"Date": "2026/11/16", "Invoice No": "EN-201", "SKU": "SKU-02", "Quantity": "1.25", "Unit Price": "89.50"},
    ]).to_excel(en_xlsx, index=False)

    res_en = DataRecognitionEngine.inspect_file(en_xlsx)
    assert res_en["detected_module"] == "RETAIL"
    assert res_en["missing_required_fields"] == []
    assert res_en["column_mappings"]["Invoice No"] == "receipt_no"
    assert res_en["column_mappings"]["Unit Price"] == "unit_price"

    canon_en = DataRecognitionEngine.transform_to_canonical(
        en_xlsx, res_en["column_mappings"], module="RETAIL", user_approved=True
    )
    assert canon_en["status"] == "PROCESSED"
    assert canon_en["valid_rows"] == 2
    assert canon_en["canonical_records"][0]["unit_price"] == Decimal("1250.75")
    assert canon_en["canonical_records"][0]["quantity"] == Decimal("3.5")


def test_csv_delimiters_dates_and_tr_en_decimals(tmp_path):
    """Noktalı virgül, virgül ve tab ayraçlı CSV'ler, farklı tarih ve TR/EN ondalık formatları."""
    semi_csv = tmp_path / "semi.csv"
    semi_csv.write_text(
        "Tarih;Fiş No;Miktar;Birim Fiyat\n"
        "15.11.2026;F-1;2,5;1.250,50\n"
        "2026-11-16;F-2;1.75;450.25\n",
        encoding="utf-8"
    )
    ins = DataRecognitionEngine.inspect_file(semi_csv)
    assert ins["detected_separator"] == ";"
    canon = DataRecognitionEngine.transform_to_canonical(
        semi_csv, ins["column_mappings"], module="RETAIL", user_approved=True
    )
    assert canon["status"] == "PROCESSED"
    assert canon["canonical_records"][0]["record_date"] == "2026-11-15"
    assert canon["canonical_records"][0]["quantity"] == Decimal("2.5")
    assert canon["canonical_records"][0]["unit_price"] == Decimal("1250.50")
    assert canon["canonical_records"][1]["record_date"] == "2026-11-16"
    assert canon["canonical_records"][1]["unit_price"] == Decimal("450.25")

    tab_csv = tmp_path / "tabbed.csv"
    tab_csv.write_text(
        "Date\tReceipt\tQuantity\tPrice\n"
        "15/11/2026\tT-1\t4\t100.00\n",
        encoding="utf-8"
    )
    ins_t = DataRecognitionEngine.inspect_file(tab_csv)
    assert ins_t["detected_separator"] == "\t"
    assert ins_t["missing_required_fields"] == []


def test_missing_extra_duplicate_columns_and_user_approval_rejection(memory_db, tmp_path):
    """
    Eksik zorunlu sütunlar, fazladan sütunlar, aynı isimli (mükerrer) sütunlar,
    yanlış veri tipi, bozuk satırlar, kullanıcı reddi ve onaylı aktarım geçmişi.
    """
    # 1. Eksik zorunlu sütun + fazladan sütunlar
    missing_csv = tmp_path / "missing_and_extra.csv"
    missing_csv.write_text(
        "Tarih;Fiş No;Ozel_Not_Kolonu;Depo_Aciklama\n"
        "2026-11-15;F-10;Not1;Aciklama1\n",
        encoding="utf-8"
    )
    ins_m = DataRecognitionEngine.inspect_file(missing_csv)
    assert "quantity" in ins_m["missing_required_fields"]
    assert "unit_price" in ins_m["missing_required_fields"]
    assert "Ozel_Not_Kolonu" in ins_m["extra_columns"]
    assert ins_m["requires_user_approval"] is True

    # 2. Aynı isimli (mükerrer) sütun tespiti
    dup_csv = tmp_path / "duplicate_cols.csv"
    dup_csv.write_text(
        "Tarih;Fiş No;Miktar;Miktar;Birim Fiyat\n"
        "2026-11-15;F-20;1.5;2.5;100\n",
        encoding="utf-8"
    )
    ins_d = DataRecognitionEngine.inspect_file(dup_csv)
    assert "Miktar" in ins_d["duplicate_columns"]
    assert ins_d["status"] == "MANUAL_MAPPING_REQUIRED"

    # 3. Yanlış veri tipi ve bozuk satırların ayrı raporlanması
    bad_rows_csv = tmp_path / "mixed_valid_and_corrupt.csv"
    bad_rows_csv.write_text(
        "Tarih;Fiş No;Miktar;Birim Fiyat\n"
        "2026-11-15;F-OK-1;2,5;120,00\n"
        "GECERSIZ_TARIH;F-BAD-1;BES_KILO;120,00\n"
        "2026-11-15;F-BAD-2;-3;100,00\n"
        "2026-11-15;;1;100,00\n",
        encoding="utf-8"
    )
    ins_b = DataRecognitionEngine.inspect_file(bad_rows_csv)

    # 4. Kullanıcı reddederse hiçbir dönüşüm/aktarım yapılmamalı
    rejected = DataRecognitionEngine.transform_to_canonical(
        bad_rows_csv, ins_b["column_mappings"], module="RETAIL", user_approved=False
    )
    assert rejected["status"] == "REJECTED_BY_USER"
    assert rejected["valid_rows"] == 0
    assert rejected["canonical_records"] == []

    # 5. Kullanıcı onayladığında geçerli satırlar kanonik modele geçer, hatalı satırlar ayrı raporlanır
    approved = DataRecognitionEngine.transform_to_canonical(
        bad_rows_csv, ins_b["column_mappings"], module="RETAIL",
        user_approved=True, db=memory_db, tenant_id="T-RET", approved_by="admin_1"
    )
    assert approved["status"] == "PARTIAL"
    assert approved["total_rows"] == 4
    assert approved["valid_rows"] == 1
    assert approved["error_rows"] == 3
    assert len(approved["error_rows_report"]) == 3
    assert approved["canonical_records"][0]["receipt_no"] == "F-OK-1"


def test_custom_company_headers_with_profile_memory_and_duplicate_tracking(memory_db, tmp_path):
    """
    Sözlükte hiç bulunmayan özel firma başlıklarının (örn: Evrak_Ref_Kodu, Stok_Mik, Fiyat_TL):
    1) İlk yüklemede manuel eşleştirme (custom_column_map) ile içeri alınması,
    2) MappingProfile olarak kaydedilip 2. dosyada %100 otomatik tanınması,
    3) Aynı dosyanın SHA-256 ile daha önce yüklendiğinin tespit edilmesi.
    """
    from backend.app.models.retail import RetailTenant, Branch
    from backend.app.adapters.retail_excel_adapter import RetailExcelAdapter

    t = RetailTenant(id="T-CUST", code="OZEL_FIRMA", name="Özel ERP Firması")
    memory_db.add(t)
    memory_db.flush()
    br = Branch(id="BR-CUST-1", tenant_id=t.id, code="C1", name="Merkez", is_active=True)
    memory_db.add(br)
    memory_db.commit()

    custom_csv_1 = tmp_path / "ozel_erp_gun1.csv"
    custom_csv_1.write_text(
        "Evrak_Ref_Kodu;Kayit_Gunu;Malzeme_Ref;Stok_Mik;Fiyat_TL\n"
        "EVR-901;14.12.2026;8690001001;2,5;410,00\n"
        "EVR-902;14.12.2026;8690001002;1,0;550,00\n",
        encoding="utf-8-sig"
    )

    # 1. İlk inceleme: özel başlıklar sözlükte olmadığı için kullanıcı eşleştirmesi ister
    ins1 = DataRecognitionEngine.inspect_file(custom_csv_1, db=memory_db, tenant_id=t.id)
    assert ins1["is_known_profile"] is False
    assert "receipt_no" in ins1["missing_required_fields"]

    # 2. Kullanıcı eşleştirmeyi seçer ve onaylar
    user_map = {
        "Evrak_Ref_Kodu": "receipt_no",
        "Kayit_Gunu": "record_date",
        "Malzeme_Ref": "barcode",
        "Stok_Mik": "quantity",
        "Fiyat_TL": "unit_price"
    }
    parsed = RetailExcelAdapter.parse_and_validate(custom_csv_1, custom_column_map=user_map)
    assert parsed["valid_rows_count"] == 2
    assert parsed["receipts_count"] == 2
    assert parsed["total_net_turnover"] == Decimal("1575.00")

    commit_res = RetailExcelAdapter.commit_to_database(memory_db, parsed, t.id, br.id, imported_by="admin")
    assert commit_res["committed_receipts_count"] == 2

    # 3. Şablonu profil olarak kaydet
    DataRecognitionEngine.save_approved_profile(
        db=memory_db,
        tenant_id=t.id,
        profile_name="Ozel_ERP_Sablonu",
        fingerprint=ins1["schema_fingerprint"],
        dataset_type="RETAIL_SALES",
        column_mappings=user_map,
        approved_by="admin"
    )

    # 4. Aynı dosya tekrar seçilirse "daha önce yüklendi" olarak yakalanmalı
    prev_ts = RetailExcelAdapter.is_file_already_imported(memory_db, t.id, parsed["file_hash"])
    assert prev_ts is not None

    # 5. Ertesi gün aynı özel başlıklarla yeni dosya geldiğinde %100 otomatik profil tanınmalı
    custom_csv_2 = tmp_path / "ozel_erp_gun2.csv"
    custom_csv_2.write_text(
        "Evrak_Ref_Kodu;Kayit_Gunu;Malzeme_Ref;Stok_Mik;Fiyat_TL\n"
        "EVR-903;15.12.2026;8690001001;3,0;410,00\n",
        encoding="utf-8-sig"
    )
    ins2 = DataRecognitionEngine.inspect_file(custom_csv_2, db=memory_db, tenant_id=t.id)
    assert ins2["is_known_profile"] is True
    assert ins2["status"] == "KNOWN_PROFILE_MATCHED"
    assert ins2["column_mappings"]["Evrak_Ref_Kodu"] == "receipt_no"
    assert RetailExcelAdapter.is_file_already_imported(memory_db, t.id, ins2["file_hash"]) is None

