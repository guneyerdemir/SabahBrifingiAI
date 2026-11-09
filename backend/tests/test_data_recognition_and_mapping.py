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

