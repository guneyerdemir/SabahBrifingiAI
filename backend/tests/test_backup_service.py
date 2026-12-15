"""
SabahBrifingiAI — Veritabanı Yedekleme ve Felaket Kurtarma (Disaster Recovery) Testleri
- SQLite Online Hot Backup & SHA256 checksum doğrulaması
- Geri yükleme öncesi otomatik pre-restore safety snapshot alma
- PRAGMA integrity_check ile bozuk yedekleri reddetme
- Veritabanı felaket kurtarma (restore) doğrulama
"""

import os
import sqlite3
import pytest
from pathlib import Path
from backend.app.core import backup_service
from backend.app.core.backup_service import (
    create_database_backup,
    restore_database_backup,
    list_available_backups,
    rotate_old_backups,
    calculate_sha256,
)
from backend.app.core.config import settings


@pytest.fixture(autouse=True)
def isolated_backup_dir(tmp_path, monkeypatch):
    """Tüm yedekleme testlerini geçici klasöre izole eder; gerçek data/backups'a asla yazmaz."""
    iso_dir = tmp_path / "isolated_backups"
    iso_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(backup_service, "BACKUP_DIR", iso_dir)
    return iso_dir


def test_create_database_backup_and_checksum(tmp_path, monkeypatch, isolated_backup_dir):
    """Canlı SQLite veritabanının atomik yedeğini alma ve SHA256 doğrulaması."""
    # Test için izole geçici DB oluştur
    test_db = tmp_path / "test_live.db"
    conn = sqlite3.connect(str(test_db))
    conn.execute("CREATE TABLE test_data (id INTEGER PRIMARY KEY, note TEXT);")
    conn.execute("INSERT INTO test_data (note) VALUES ('Kritik Veri 1');")
    conn.commit()
    conn.close()

    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite:///{test_db}")

    backup_res = create_database_backup(custom_tag="UNIT_TEST", backup_dir=isolated_backup_dir)
    assert backup_res["status"] == "SUCCESS"
    assert backup_res["type"] == "SQLITE_HOT_BACKUP"
    assert "sha256" in backup_res
    assert Path(backup_res["backup_file"]).exists()
    assert Path(backup_res["backup_file"]).resolve().is_relative_to(isolated_backup_dir.resolve())

    # SHA256 bütünlüğünü doğrula
    actual_hash = calculate_sha256(Path(backup_res["backup_file"]))
    assert backup_res["sha256"] == actual_hash

    # Yedek dosyasının SQLite bütünlük kontrolünü test et
    backup_conn = sqlite3.connect(backup_res["backup_file"])
    cursor = backup_conn.cursor()
    cursor.execute("PRAGMA integrity_check;")
    assert cursor.fetchone()[0] == "ok"

    cursor.execute("SELECT note FROM test_data WHERE id=1;")
    assert cursor.fetchone()[0] == "Kritik Veri 1"
    backup_conn.close()


def test_restore_database_with_pre_restore_safety_snapshot(tmp_path, monkeypatch, isolated_backup_dir):
    """Felaket Kurtarma Testi: Geri yükleme öncesi emniyet kopyası alınmalı ve veri kurtarılmalı."""
    test_db = tmp_path / "test_dr.db"
    conn = sqlite3.connect(str(test_db))
    conn.execute("CREATE TABLE products (id INT PRIMARY KEY, name TEXT);")
    conn.execute("INSERT INTO products VALUES (1, 'Eski Orijinal Ürün');")
    conn.commit()
    conn.close()

    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite:///{test_db}")

    # 1. İyi durumdaki yedeği al
    good_backup = create_database_backup(custom_tag="GOOD_STATE", backup_dir=isolated_backup_dir)

    # 2. Canlı veritabanını boz / değiştir (Simüle felaket)
    conn2 = sqlite3.connect(str(test_db))
    conn2.execute("UPDATE products SET name='BOZULMUŞ VERİ' WHERE id=1;")
    conn2.commit()
    conn2.close()

    # 3. Geri yükle (Restore)
    restore_res = restore_database_backup(
        good_backup["backup_file"],
        backup_dir=isolated_backup_dir,
        allowed_backup_dir=isolated_backup_dir
    )
    assert restore_res["status"] == "RESTORED"
    assert Path(restore_res["safety_snapshot"]).exists()
    assert Path(restore_res["safety_snapshot"]).resolve().is_relative_to(isolated_backup_dir.resolve())
    assert "PRE_RESTORE_SAFETY" in restore_res["safety_snapshot"]

    # 4. Verinin orijinal haline döndüğünü doğrula
    conn3 = sqlite3.connect(str(test_db))
    val = conn3.execute("SELECT name FROM products WHERE id=1;").fetchone()[0]
    assert val == "Eski Orijinal Ürün"
    conn3.close()


def test_restore_corrupted_backup_rejected(tmp_path, monkeypatch, isolated_backup_dir):
    """Bozuk / hasarlı yedek dosyasının PRAGMA bütünlük kontrolünden geçemeyip reddedilmesi."""
    test_db = tmp_path / "test_target.db"
    conn = sqlite3.connect(str(test_db))
    conn.execute("CREATE TABLE dummy (x INT);")
    conn.commit()
    conn.close()

    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite:///{test_db}")

    # Bozuk sahte yedek dosyası oluştur
    corrupt_file = isolated_backup_dir / "corrupt_backup.db"
    corrupt_file.write_bytes(b"BU_GECERSIZ_BIR_SQLITE_DOSYASIDIR_HATA_VERMELI")

    with pytest.raises(Exception):
        restore_database_backup(str(corrupt_file), backup_dir=isolated_backup_dir)


def test_list_and_rotate_backups(isolated_backup_dir):
    """Mevcut yedeklerin listelenmesi ve eski yedek rotasyonu fonksiyonlarının testi (izole dizinde)."""
    backups = list_available_backups(backup_dir=isolated_backup_dir)
    assert isinstance(backups, list)

    # 365 gün saklama politikası testi (yeni oluşturulanlar silinmemeli)
    deleted = rotate_old_backups(keep_days=365, backup_dir=isolated_backup_dir)
    assert isinstance(deleted, int)
    assert deleted == 0
