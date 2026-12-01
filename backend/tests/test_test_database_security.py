"""
SabahBrifingiAI — Test Veritabanı Güvenliği ve İzolasyon Doğrulama Test Paketi (FAZ 2)

Tüm 10 güvenlik kabul senaryosunu gerçek müşteri/üretim veritabanlarına hiç bağlanmadan doğrular:
1. SQLite `:memory:` test bağlantısı -> Kabul
2. Benzersiz ve izole test DB dosyası -> Kabul
3. Üretim DB URL'si -> Reddedilmeli
4. Geliştirme DB URL'si -> Reddedilmeli
5. Mevcut müşteri DB dosyası -> Reddedilmeli
6. Test dizini dışındaki DB dosyası -> Reddedilmeli
7. Sembolik bağlantıyla test alanı dışına çıkış -> Reddedilmeli
8. Test ortamı belirtilmemiş -> Reddedilmeli
9. Aynı test tenant kimliğinin mevcut olması -> Güvenli şekilde reddedilmeli
10. Yanlış tenant'a ait kayıtların silinmesi -> Engellenmeli
"""

import os
import uuid
import pytest
from pathlib import Path
from decimal import Decimal
from datetime import date, timedelta, datetime
from unittest.mock import patch

from backend.app.core.test_safety import TestDatabaseGuard, SecurityViolationError
from backend.app.models.base import Base, engine as app_global_engine
from backend.app.models.retail import (
    RetailTenant, Branch, VatRate, ProductCategory, Product, ProductBatch,
    SalesTransaction, SalesItem
)
from scripts.generate_comprehensive_test_package import generate_comprehensive_test_data


def test_01_sqlite_memory_connection_accepted():
    """1. Varsayılan SQLite :memory: test bağlantısı kabul edilmeli ve global engine'den ayrı olmalı."""
    assert TestDatabaseGuard.validate_test_database("sqlite:///:memory:", env_name="test") is True
    engine, SessionClass = TestDatabaseGuard.create_safe_test_engine()
    try:
        assert engine is not app_global_engine
        assert TestDatabaseGuard.get_url_from_target(engine) == "sqlite:///:memory:"
        db = SessionClass()
        assert db.get_bind() is engine
        db.close()
    finally:
        engine.dispose()


def test_02_unique_isolated_physical_test_db_accepted():
    """2. İzole test dizininde oluşturulan benzersiz yeni fiziksel test DB dosyası kabul edilmeli."""
    unique_path = TestDatabaseGuard.generate_unique_test_db_path(prefix="sb_unit_test")
    assert not unique_path.exists()
    engine, SessionClass = TestDatabaseGuard.create_safe_test_engine(db_path=str(unique_path))
    try:
        Base.metadata.create_all(bind=engine)
        assert unique_path.exists()
        assert unique_path.resolve().is_relative_to(TestDatabaseGuard.ISOLATED_TEST_DB_DIR)
    finally:
        engine.dispose()
        unique_path.unlink(missing_ok=True)


def test_03_production_db_url_is_strictly_rejected():
    """3. Üretim DB URL'si (adında test geçse bile!) gerçek bağlantı kurmadan reddedilmelidir."""
    prod_urls = [
        "sqlite:///data/storage/sabah_brifingi.db",
        "sqlite:///C:/SabahBrifingiAI/data/storage/sabah_brifingi.db",
        "sqlite:///data/test_data/isolated_dbs/test_sabah_brifingi.db",
        "postgresql://user:pass@prod-db.internal:5432/sabah_production",
        "postgresql://user:pass@localhost:5432/test_db",
        "sqlite:///production_live.db",
    ]
    for url in prod_urls:
        with pytest.raises(SecurityViolationError):
            TestDatabaseGuard.validate_test_database(url, env_name="test")

    # Uygulamanın global engine nesnesi de reddedilmeli
    with pytest.raises(SecurityViolationError):
        TestDatabaseGuard.validate_test_database(app_global_engine, env_name="test")


def test_04_development_db_url_is_strictly_rejected():
    """4. Geliştirme DB URL'si reddedilmelidir."""
    dev_urls = [
        "sqlite:///dev.db",
        "sqlite:///data/development.db",
        "sqlite:///data/test_data/isolated_dbs/dev_test.db",
        "sqlite:///musteri_kayitlari.db",
        "sqlite:///gercek_magaza.db",
        "postgresql://dev:dev@localhost:5432/sabah_dev",
    ]
    for url in dev_urls:
        with pytest.raises(SecurityViolationError):
            TestDatabaseGuard.validate_test_database(url, env_name="test")


def test_05_existing_customer_or_existing_db_file_rejected():
    """5. Mevcut müşteri DB dosyası veya üzerine yazılacak mevcut herhangi bir dosya reddedilmelidir."""
    # Gerçek depolama dizinindeki müşteri dosyası (bağlantı kurmadan yol kontrolü)
    customer_db = TestDatabaseGuard.PRODUCTION_STORAGE_DIR / "sabah_brifingi.db"
    with pytest.raises(SecurityViolationError):
        TestDatabaseGuard.create_safe_test_engine(db_path=str(customer_db))

    # İzole dizin içinde dahi mevcut bir dosyanın üzerine yazma reddedilmeli
    existing_file = TestDatabaseGuard.generate_unique_test_db_path(prefix="sb_existing_test")
    existing_file.write_bytes(b"existing-content")
    try:
        with pytest.raises(SecurityViolationError, match="üzerine yazılması yasaktır"):
            TestDatabaseGuard.create_safe_test_engine(db_path=str(existing_file))
    finally:
        existing_file.unlink(missing_ok=True)


def test_06_db_outside_isolated_test_dir_rejected(tmp_path):
    """6. Adında 'test' geçse dahi izole test dizini dışındaki DB dosyaları reddedilmelidir."""
    outside_db = tmp_path / "completely_valid_name_test.db"
    with pytest.raises(SecurityViolationError, match="izole test dizini"):
        TestDatabaseGuard.create_safe_test_engine(db_path=str(outside_db))

    # Path traversal ile izole dizinden kaçma girişimi
    traversal_path = str(TestDatabaseGuard.ISOLATED_TEST_DB_DIR / ".." / ".." / "storage" / "escape_test.db")
    with pytest.raises(SecurityViolationError, match="üst dizine geçiş"):
        TestDatabaseGuard.create_safe_test_engine(db_path=traversal_path)


def test_07_symlink_escape_outside_test_dir_rejected(tmp_path):
    """7. Sembolik bağlantı (symlink) ile test alanı dışına çıkış kesin olarak reddedilmelidir."""
    target_outside = tmp_path / "outside_secret.db"
    target_outside.write_bytes(b"sensitive")

    link_inside = TestDatabaseGuard.ISOLATED_TEST_DB_DIR / f"sb_symlink_{uuid.uuid4().hex[:8]}.db"
    TestDatabaseGuard.ISOLATED_TEST_DB_DIR.mkdir(parents=True, exist_ok=True)

    symlink_created = False
    try:
        os.symlink(str(target_outside), str(link_inside))
        symlink_created = True
    except (OSError, NotImplementedError):
        symlink_created = False

    if symlink_created:
        try:
            with pytest.raises(SecurityViolationError, match="Sembolik bağlantı"):
                TestDatabaseGuard.create_safe_test_engine(db_path=str(link_inside))
        finally:
            link_inside.unlink(missing_ok=True)
    else:
        # Windows'ta symlink oluşturma ayrıcalığı yoksa islink & realpath simülasyonuyla doğrula
        fake_link = TestDatabaseGuard.ISOLATED_TEST_DB_DIR / f"sb_symlink_{uuid.uuid4().hex[:8]}.db"
        with patch("os.path.islink", side_effect=lambda p: str(p) == str(fake_link)):
            with pytest.raises(SecurityViolationError, match="Sembolik bağlantı"):
                TestDatabaseGuard.create_safe_test_engine(db_path=str(fake_link))

        # realpath test alanı dışını gösterirse de reddedilmeli
        with patch("os.path.realpath", side_effect=lambda p: str(target_outside) if str(fake_link) in str(p) else os.path.abspath(str(p))):
            with pytest.raises(SecurityViolationError, match="izole test dizini"):
                TestDatabaseGuard.create_safe_test_engine(db_path=str(fake_link))


def test_08_missing_or_prod_test_environment_rejected(monkeypatch):
    """8. Test ortamı belirtilmemişse veya prod/dev ise reddedilmeli ve SABAH_ENV otomatik ayarlanmamalı."""
    monkeypatch.delenv("SABAH_ENV", raising=False)
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)

    with pytest.raises(SecurityViolationError, match="yalnızca açıkça tanımlanmış TEST ortamında"):
        TestDatabaseGuard.validate_test_database("sqlite:///:memory:", env_name=None)

    with pytest.raises(SecurityViolationError, match="yalnızca açıkça tanımlanmış TEST ortamında"):
        TestDatabaseGuard.create_safe_test_engine()

    # SABAH_ENV kod tarafından otomatik olarak 'test' yapılmamış olmalı!
    assert os.getenv("SABAH_ENV") is None

    # SABAH_ENV=production iken pytest içinde bile reddedilmeli
    monkeypatch.setenv("SABAH_ENV", "production")
    with pytest.raises(SecurityViolationError, match="Üretim veya geliştirme ortamında"):
        TestDatabaseGuard.validate_test_database("sqlite:///:memory:", env_name="test")


def test_09_duplicate_test_tenant_id_safely_rejected():
    """9. Aynı test tenant kimliği veritabanında zaten mevcutsa güvenli şekilde reddedilmelidir."""
    engine, SessionClass = TestDatabaseGuard.create_safe_test_engine()
    db = SessionClass()
    fixed_run_id = "a1b2c3d4"
    try:
        # İlk çalıştırma başarılı olmalı
        ctx1 = generate_comprehensive_test_data(
            target_engine=engine, target_session=db, run_id=fixed_run_id, write_fixtures=False
        )
        assert ctx1["ret_tenant_id"] == f"TEST-RUN-{fixed_run_id}-RET"

        # Aynı run_id / aynı tenant ID ile ikinci çalıştırma REDDEDİLMELİ!
        with pytest.raises(SecurityViolationError, match="zaten mevcut"):
            generate_comprehensive_test_data(
                target_engine=engine, target_session=db, run_id=fixed_run_id, write_fixtures=False
            )
    finally:
        db.close()
        engine.dispose()


def test_10_wrong_or_real_tenant_deletion_blocked_and_data_preserved():
    """10. Yanlış tenant'a veya gerçek müşteriye ait kayıtların silinmesi engellenmelidir."""
    engine, SessionClass = TestDatabaseGuard.create_safe_test_engine()
    Base.metadata.create_all(bind=engine)
    db = SessionClass()
    try:
        # 1. Gerçek müşteri kaydı ekle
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
        db.commit()

        # 2. İki ayrı test çalıştırması oluştur (benzersiz tenant ID'lerle)
        ctx_run1 = generate_comprehensive_test_data(target_engine=engine, target_session=db, write_fixtures=False)
        ctx_run2 = generate_comprehensive_test_data(target_engine=engine, target_session=db, write_fixtures=False)

        # 3a. Gerçek müşteri tenant'ı temizlenmeye çalışılırsa ENGELLENMELİ
        with pytest.raises(SecurityViolationError, match="Gerçek müşteri veya geçersiz tenant"):
            TestDatabaseGuard.cleanup_test_run_data(
                db=db,
                target_engine=engine,
                tenant_ids_to_delete=["T-REAL-CLIENT-88"],
                allowed_run_tenants=ctx_run1["run_tenant_ids"]
            )

        # 3b. Run 1 temizlik kapsamından Run 2'nin tenant'ı silinmeye çalışılırsa ENGELLENMELİ
        with pytest.raises(SecurityViolationError, match="Yanlış veya başka bir çalıştırmaya ait tenant"):
            TestDatabaseGuard.cleanup_test_run_data(
                db=db,
                target_engine=engine,
                tenant_ids_to_delete=[ctx_run2["ret_tenant_id"]],
                allowed_run_tenants=ctx_run1["run_tenant_ids"]
            )

        # 3c. Run 1'in kendi tenant'larını temizlemek başarılı olmalı ve Run 2 ile gerçek müşteriye DOKUNMAMALI
        deleted = TestDatabaseGuard.cleanup_test_run_data(
            db=db,
            target_engine=engine,
            tenant_ids_to_delete=ctx_run1["run_tenant_ids"],
            allowed_run_tenants=ctx_run1["run_tenant_ids"]
        )
        assert deleted > 0

        # Run 1 silinmiş olmalı
        assert db.query(RetailTenant).filter_by(id=ctx_run1["ret_tenant_id"]).first() is None
        # Run 2 ve Gerçek müşteri KORUNMUŞ olmalı
        assert db.query(RetailTenant).filter_by(id=ctx_run2["ret_tenant_id"]).first() is not None
        assert db.query(RetailTenant).filter_by(id="T-REAL-CLIENT-88").first() is not None
        assert db.query(Branch).filter_by(id="BR-REAL-01").first() is not None
    finally:
        db.close()
        engine.dispose()
