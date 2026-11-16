"""
SabahBrifingiAI — Test Veritabanı Güvenliği ve İzolasyon Doğrulama Test Paketi (FAZ 2)

Bu testler; üretim, geliştirme ve gerçek müşteri veritabanlarının test araçları tarafından
asla hedeflenemeyeceğini, tenant filtreleme kurallarını ve otomatik güvenlik mekanizmalarını doğrular.
"""

import os
import pytest
from pathlib import Path
from decimal import Decimal
from datetime import date, timedelta, datetime
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.test_safety import TestDatabaseGuard, SecurityViolationError
from backend.app.models.base import Base
from backend.app.models.retail import (
    RetailTenant, Branch, VatRate, ProductCategory, Product, ProductBatch,
    SalesTransaction, SalesItem, SalesItemBatchAllocation, SpoilageRecord
)
from scripts.generate_comprehensive_test_package import generate_comprehensive_test_data


def test_production_db_url_is_strictly_rejected():
    """Üretim veritabanı URL'si ile test çalıştırılmak istendiğinde SecurityViolationError fırlatılmalıdır."""
    prod_urls = [
        "sqlite:///data/storage/sabah_brifingi.db",
        "sqlite:///C:/SabahBrifingiAI/data/storage/sabah_brifingi.db",
        "postgresql://user:pass@localhost:5432/sabah_production",
        "sqlite:///production_live.db"
    ]
    for url in prod_urls:
        with pytest.raises(SecurityViolationError, match="Üretim veya geliştirme"):
            TestDatabaseGuard.validate_test_database(url, env_name="test")


def test_development_db_url_is_strictly_rejected():
    """Geliştirme veritabanı URL'si ile test çalıştırılmak istendiğinde SecurityViolationError fırlatılmalıdır."""
    dev_urls = [
        "sqlite:///dev.db",
        "sqlite:///data/development.db",
        "sqlite:///musteri_kayitlari.db",
        "sqlite:///gercek_magaza.db"
    ]
    for url in dev_urls:
        with pytest.raises(SecurityViolationError):
            TestDatabaseGuard.validate_test_database(url, env_name="test")


def test_missing_test_environment_is_rejected(monkeypatch):
    """SABAH_ENV veya ENVIRONMENT 'test' olarak tanımlı değilse ve pytest bayrağı yoksa işlem reddedilmeli."""
    monkeypatch.delenv("SABAH_ENV", raising=False)
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)

    with pytest.raises(SecurityViolationError, match="yalnızca açıkça tanımlanmış TEST ortamında"):
        TestDatabaseGuard.validate_test_database("sqlite:///:memory:", env_name=None)


def test_unverified_db_name_without_test_keyword_is_rejected():
    """Adında 'test' bulunmayan veya ':memory:' olmayan rastgele bir dosya adı reddedilmelidir."""
    unverified_urls = [
        "sqlite:///sirket_verisi.db",
        "sqlite:///app_database.db",
        "sqlite:///magaza_2026.db"
    ]
    for url in unverified_urls:
        with pytest.raises(SecurityViolationError, match="Veritabanı adı test ortamına ait olarak doğrulanamadı"):
            TestDatabaseGuard.validate_test_database(url, env_name="test")


def test_real_client_tenant_cannot_be_manipulated_or_deleted():
    """Gerçek müşteri kiracı kimliği verildiğinde silme veya manipülasyon izni kesinlikle verilmemelidir."""
    real_tenant_ids = [
        "T-CLIENT-001",
        "MUSTERI-GURME-01",
        "TENANT-REAL-CORP",
        "T-CANLI"
    ]
    for tid in real_tenant_ids:
        with pytest.raises(SecurityViolationError, match="Gerçek müşteri tenant'ı"):
            TestDatabaseGuard.assert_tenant_is_test(tid)


def test_generator_preserves_real_client_data_in_database(tmp_path):
    """
    Test veri üreticisi çalıştırıldığında, veritabanında var olan gerçek müşteri tenant verilerinin
    asla silinmediğini ve zarar görmediğini doğrular.
    """
    # İzole test DB oluştur
    test_db_file = tmp_path / "safety_test.db"
    engine, Session = TestDatabaseGuard.create_safe_test_engine(db_path=str(test_db_file))
    Base.metadata.create_all(bind=engine)
    db = Session()

    try:
        # 1. Gerçek Müşteri (Live / Real Client) Kayıtlarını Ekle
        real_tenant = RetailTenant(
            id="T-REAL-CLIENT-88",
            code="REAL_LEZZET",
            name="Gerçek Müşteri Gıda A.Ş.",
            tax_number="5556667778"
        )
        db.add(real_tenant)

        real_branch = Branch(
            id="BR-REAL-01",
            tenant_id=real_tenant.id,
            code="REAL_SUBE",
            name="Gerçek Şube",
            target_daily_turnover=Decimal("100000.00"),
            is_active=True
        )
        db.add(real_branch)

        real_vat = VatRate(name="Gerçek KDV", rate=Decimal("0.1000"))
        db.add(real_vat)
        db.flush()

        real_cat = ProductCategory(
            id="CAT-REAL-01",
            tenant_id=real_tenant.id,
            code="REAL_KAT",
            name="Gerçek Kategori"
        )
        db.add(real_cat)

        real_prod = Product(
            id="PRD-REAL-01",
            tenant_id=real_tenant.id,
            category_id=real_cat.id,
            barcode="8699999999",
            sku_code="REAL-SKU",
            name="Gerçek Müşteri Özel Peyniri",
            unit="KG",
            is_weighted=True,
            shelf_life_days=60,
            min_stock_level=Decimal("10.000"),
            vat_rate_id=real_vat.id,
            is_active=True
        )
        db.add(real_prod)
        db.flush()

        real_batch = ProductBatch(
            id="LOT-REAL-01",
            tenant_id=real_tenant.id,
            branch_id=real_branch.id,
            product_id=real_prod.id,
            batch_code="LOT-REAL-2026",
            received_date=date.today() - timedelta(days=5),
            expiration_date=date.today() + timedelta(days=50),
            initial_quantity=Decimal("200.000"),
            current_quantity=Decimal("190.000"),
            unit_cost_ex_vat=Decimal("300.00"),
            is_active=True
        )
        db.add(real_batch)

        real_tx = SalesTransaction(
            id="TX-REAL-01",
            tenant_id=real_tenant.id,
            branch_id=real_branch.id,
            receipt_no="REAL-REC-001",
            transaction_uuid="UUID-REAL-001",
            transaction_time=datetime.combine(date.today() - timedelta(days=1), datetime.min.time()),
            gross_amount=Decimal("1500.00"),
            net_amount_ex_vat=Decimal("1363.64"),
            vat_amount=Decimal("136.36"),
            status="COMPLETED"
        )
        db.add(real_tx)
        db.flush()

        real_item = SalesItem(
            id="ITEM-REAL-01",
            transaction_id=real_tx.id,
            product_id=real_prod.id,
            quantity=Decimal("5.000"),
            unit="KG",
            unit_price_inc_vat=Decimal("300.00"),
            net_amount_ex_vat=Decimal("1363.64"),
            vat_rate=Decimal("0.1000"),
            total_cost_amount=Decimal("1500.00")
        )
        db.add(real_item)
        db.commit()

        # 2. Şimdi Test Veri Paketini Bu Veritabanında Üret (Test verilerini temizleyip yeniden üretir)
        generate_comprehensive_test_data(target_engine=engine, target_session=db)

        # 3. Gerçek Müşteri Kayıtlarının KORUNDUĞUNU Doğrula
        check_tenant = db.query(RetailTenant).filter_by(id="T-REAL-CLIENT-88").first()
        check_branch = db.query(Branch).filter_by(id="BR-REAL-01").first()
        check_batch = db.query(ProductBatch).filter_by(id="LOT-REAL-01").first()
        check_tx = db.query(SalesTransaction).filter_by(id="TX-REAL-01").first()
        check_item = db.query(SalesItem).filter_by(id="ITEM-REAL-01").first()

        assert check_tenant is not None, "Gerçek müşteri tenant'ı silinmiş!"
        assert check_branch is not None, "Gerçek müşteri şubesi silinmiş!"
        assert check_batch is not None, "Gerçek müşteri partisi silinmiş!"
        assert check_tx is not None, "Gerçek müşteri satış fişi silinmiş!"
        assert check_item is not None, "Gerçek müşteri satış kalemi silinmiş!"
        assert check_batch.current_quantity == Decimal("190.000"), "Gerçek müşteri stok miktarı değiştirilmiş!"

    finally:
        db.close()
        engine.dispose()


def test_physical_test_db_automatic_backup(tmp_path):
    """Fiziksel test veritabanı dosyasının temizlik/üretim öncesi otomatik yedeğinin alındığını doğrular."""
    test_file = tmp_path / "sabah_test.db"
    test_file.write_text("dummy sqlite header content for test", encoding="utf-8")

    # Guard ile yedekleme çağrısı
    backup_file = TestDatabaseGuard.backup_physical_test_db_if_exists(test_file)
    assert backup_file is not None
    assert backup_file.exists()
    assert backup_file.parent.name == "backups"
    assert backup_file.name.startswith("sabah_test_")
    assert backup_file.suffix == ".bak"
