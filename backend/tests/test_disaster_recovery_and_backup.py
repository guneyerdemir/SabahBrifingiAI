"""
Sabah Brifingi AI — Felaket Kurtarma, SHA256 Bütünlük ve Kurumsal Yedekleme Test Paketi (FAZ 8)
"""
import os
import json
import sqlite3
import subprocess
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest

from backend.app.core.config import settings
from backend.app.core import backup_service
from backend.app.core.backup_service import (
    calculate_sha256,
    verify_backup_integrity,
    create_database_backup,
    restore_database_backup,
    list_available_backups,
    rotate_old_backups,
)
from backend.app.core.test_safety import SecurityViolationError
from backend.app.main import init_database


@pytest.fixture(autouse=True)
def isolated_backup_dir(tmp_path, monkeypatch):
    """Global data/backups dizinini korur; her test için izole geçici yedek dizini sağlar."""
    iso_dir = tmp_path / "isolated_backups"
    iso_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(backup_service, "BACKUP_DIR", iso_dir)
    return iso_dir


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    db_file = tmp_path / "live_app.db"
    conn = sqlite3.connect(str(db_file))
    conn.execute("CREATE TABLE users (id INT PRIMARY KEY, username TEXT);")
    conn.execute("CREATE TABLE orders (id INT PRIMARY KEY, amount TEXT);")
    conn.execute("INSERT INTO users VALUES (1, 'yonetici');")
    conn.execute("INSERT INTO orders VALUES (10, '1250.50');")
    conn.execute("INSERT INTO orders VALUES (11, '750.00');")
    conn.commit()
    conn.close()

    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite:///{db_file}")
    yield db_file


class TestBackupIntegrityAndChecksums:
    """SHA256, metadata (manifest) ve veritabanı bütünlük kontrol testleri."""

    def test_sha256_calculation_and_sidecar_metadata(self, temp_db, isolated_backup_dir):
        real_backup_dir = Path(settings.DATA_DIR) / "backups"
        real_count_before = len(list(real_backup_dir.glob("*"))) if real_backup_dir.exists() else 0

        res = create_database_backup(custom_tag="SHA_TEST", backup_dir=isolated_backup_dir)
        backup_path = Path(res["backup_file"])
        sidecar_path = Path(f"{res['backup_file']}.sha256")
        manifest_path = Path(f"{res['backup_file']}.json")

        assert backup_path.exists()
        assert sidecar_path.exists()
        assert manifest_path.exists()
        assert backup_path.resolve().is_relative_to(isolated_backup_dir.resolve())

        # Gerçek data/backups dizinine dokunulmadığını doğrula
        real_count_after = len(list(real_backup_dir.glob("*"))) if real_backup_dir.exists() else 0
        assert real_count_before == real_count_after

        # Sidecar ve manifest metadata içeriğini doğrula
        sidecar_content = sidecar_path.read_text(encoding="utf-8").strip()
        assert res["sha256"] in sidecar_content

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert manifest["sha256"] == res["sha256"]
        assert manifest["table_counts"] == {"orders": 2, "users": 1}
        assert manifest["total_records"] == 3

        # verify_backup_integrity ile doğrula
        integrity = verify_backup_integrity(backup_path, allowed_root=isolated_backup_dir)
        assert integrity["valid"] is True
        assert integrity["sha256"] == res["sha256"]
        assert integrity["db_integrity"] == "ok"
        assert integrity["manifest"]["total_records"] == 3

    def test_corrupted_sha256_sidecar_rejected(self, temp_db, isolated_backup_dir):
        res = create_database_backup(custom_tag="TAMPER_TEST", backup_dir=isolated_backup_dir)
        backup_path = Path(res["backup_file"])
        sidecar_path = Path(f"{res['backup_file']}.sha256")

        # Sidecar hash'ini kasıtlı olarak boz
        sidecar_path.write_text("0000000000000000000000000000000000000000000000000000000000000000  bad.db")

        with pytest.raises(ValueError) as exc:
            verify_backup_integrity(backup_path, allowed_root=isolated_backup_dir)
        assert "SHA256 Uyuşmazlığı" in str(exc.value)

    def test_restore_rejected_if_file_tampered(self, temp_db, isolated_backup_dir):
        res = create_database_backup(custom_tag="TAMPER_RESTORE", backup_dir=isolated_backup_dir)
        backup_path = Path(res["backup_file"])

        # Dosya içeriğini byte seviyesinde değiştir (tampering)
        with open(backup_path, "ab") as f:
            f.write(b"EXTRANEOUS_CORRUPTED_BYTES")

        # Geri yükleme hash uyuşmazlığı nedeniyle reddedilmeli
        with pytest.raises(ValueError):
            restore_database_backup(str(backup_path), backup_dir=isolated_backup_dir)


class TestDisasterRecoveryAndRestoreFlow:
    """Felaket kurtarma, kayıt tutarlılığı ve güvenlik sınır testleri."""

    def test_pre_restore_safety_snapshot_and_record_consistency(self, temp_db, isolated_backup_dir):
        # 1. Başlangıç yedeğini al (users=1, orders=2)
        init_backup = create_database_backup(custom_tag="RESTORE_POINT", backup_dir=isolated_backup_dir)
        assert init_backup["table_counts"] == {"orders": 2, "users": 1}

        # 2. Canlı veritabanına yeni kayıt ekle ve sipariş sil
        conn = sqlite3.connect(str(temp_db))
        conn.execute("INSERT INTO users VALUES (2, 'yeni_kullanici');")
        conn.execute("DELETE FROM orders WHERE id = 11;")
        conn.commit()
        conn.close()

        # 3. Eski yedeğe geri dön
        restore_res = restore_database_backup(
            init_backup["backup_file"],
            backup_dir=isolated_backup_dir,
            allowed_backup_dir=isolated_backup_dir
        )
        assert restore_res["status"] == "RESTORED"
        assert "PRE_RESTORE_SAFETY" in restore_res["safety_snapshot"]
        assert Path(restore_res["safety_snapshot"]).exists()
        assert restore_res["table_counts"] == init_backup["table_counts"]

        # 4. Kaynak yedek ile geri yüklenen DB'nin kayıt sayısı ve içerik tutarlılığını doğrula
        conn2 = sqlite3.connect(str(temp_db))
        users_rows = conn2.execute("SELECT id, username FROM users ORDER BY id;").fetchall()
        orders_rows = conn2.execute("SELECT id, amount FROM orders ORDER BY id;").fetchall()
        conn2.close()
        assert users_rows == [(1, "yonetici")]
        assert orders_rows == [(10, "1250.50"), (11, "750.00")]

    def test_missing_backup_file_rejected(self, temp_db, isolated_backup_dir):
        missing = isolated_backup_dir / "non_existent_backup.db"
        with pytest.raises(FileNotFoundError):
            restore_database_backup(str(missing), backup_dir=isolated_backup_dir)

    def test_wrong_extension_rejected(self, temp_db, isolated_backup_dir):
        bad_ext = isolated_backup_dir / "backup_fake.txt"
        bad_ext.write_text("not a database")
        with pytest.raises(ValueError) as exc:
            restore_database_backup(str(bad_ext), backup_dir=isolated_backup_dir)
        assert "uzantı" in str(exc.value).lower()

        # SQLite hedefine .dump uzantısı verilmesi reddedilmeli
        wrong_driver_ext = isolated_backup_dir / "pg_only.dump"
        wrong_driver_ext.write_bytes(b"PGDUMP")
        with pytest.raises(ValueError) as exc2:
            restore_database_backup(str(wrong_driver_ext), backup_dir=isolated_backup_dir)
        assert "uyumsuz" in str(exc2.value).lower()

    def test_unauthorized_directory_path_rejected(self, temp_db, tmp_path, isolated_backup_dir):
        outside_dir = tmp_path / "outside"
        outside_dir.mkdir()
        outside_backup = create_database_backup(custom_tag="OUTSIDE", backup_dir=outside_dir)

        with pytest.raises(ValueError) as exc:
            restore_database_backup(
                outside_backup["backup_file"],
                backup_dir=isolated_backup_dir,
                allowed_backup_dir=isolated_backup_dir
            )
        assert "Yetkisiz yedek dosya yolu" in str(exc.value)

    def test_path_traversal_rejected(self, temp_db, isolated_backup_dir):
        with pytest.raises(ValueError) as exc:
            restore_database_backup("../../etc/shadow.db", backup_dir=isolated_backup_dir)
        assert "Path traversal" in str(exc.value)

    def test_postgres_restore_command_execution(self, monkeypatch, isolated_backup_dir):
        """PostgreSQL pg_restore komutunun doğru argümanlarla çağrıldığını doğrula."""
        fake_pg_url = "postgresql://user:pass@localhost:5432/sabah_db"
        monkeypatch.setattr(settings, "DATABASE_URL", fake_pg_url)

        # Sahte dump dosyası (izole dizinde)
        dummy_dump = isolated_backup_dir / "test_fake.dump"
        dummy_dump.write_bytes(b"PG_DUMP_BINARY_DATA")

        with patch("backend.app.core.backup_service.create_database_backup") as mock_backup, \
             patch("backend.app.core.backup_service.subprocess.run") as mock_run:

            mock_backup.return_value = {
                "backup_file": str(isolated_backup_dir / "pre_restore.dump"),
                "filename": "pre_restore.dump"
            }
            mock_run.return_value = MagicMock(returncode=0, stderr="")

            res = restore_database_backup(
                str(dummy_dump),
                backup_dir=isolated_backup_dir,
                allowed_backup_dir=isolated_backup_dir
            )
            assert res["status"] == "RESTORED"
            assert res["type"] == "POSTGRES_PG_RESTORE"

            # pg_restore komut argümanlarını doğrula
            mock_run.assert_called_once()
            called_cmd = mock_run.call_args[0][0]
            assert called_cmd[0] == "pg_restore"
            assert "--clean" in called_cmd
            assert "--if-exists" in called_cmd
            assert "-d" in called_cmd
            assert fake_pg_url in called_cmd


class TestBackupRetentionAndSafetyRules:
    """Yedekleme saklama politikası ve uygulama başlangıç DB güvenliği testleri."""

    def test_pre_restore_safety_backups_never_deleted_by_rotation(self, isolated_backup_dir):
        # İzole dizinde sahte yedek dosyaları oluştur
        f1 = isolated_backup_dir / "sabah_brifingi_backup_20200101_000000.db"
        f1.write_text("old1")
        f2 = isolated_backup_dir / "sabah_brifingi_backup_20200102_000000_PRE_RESTORE_SAFETY.db"
        f2.write_text("safety")
        f3 = isolated_backup_dir / "sabah_brifingi_backup_20261116_000000.db"
        f3.write_text("new1")
        f4 = isolated_backup_dir / "sabah_brifingi_backup_20261116_010000.db"
        f4.write_text("new2")
        f5 = isolated_backup_dir / "sabah_brifingi_backup_20261116_020000.db"
        f5.write_text("new3")

        # f1 ve f2'nin mtime değerini 2020'ye çek
        old_ts = 1577836800  # 2020-01-01
        os.utime(f1, (old_ts, old_ts))
        os.utime(f2, (old_ts, old_ts))

        # 30 günden eski olanları temizle (izole dizin üzerinde)
        deleted = rotate_old_backups(keep_days=30, keep_min_count=2, backup_dir=isolated_backup_dir)

        assert deleted == 1
        assert not f1.exists()
        # PRE_RESTORE_SAFETY yedeği 2020 tarihli olsa dahi silinmemeli
        assert f2.exists()

    def test_init_database_blocks_real_db_in_test_runtime(self):
        """Test ortamında init_database() canlı/gerçek DB URL'si ile çağrılırsa fail-closed reddetmeli."""
        with pytest.raises(SecurityViolationError):
            init_database(db_url="sqlite:///c:/SabahBrifingiAI/data/storage/sabah_brifingi.db")

        with pytest.raises(SecurityViolationError):
            init_database(db_url="postgresql://user:pass@prod-db.internal:5432/sabah_production")

    def test_init_database_allows_in_memory_db_in_test_runtime(self):
        """Test ortamında :memory: SQLite motoru ile init_database() güvenli şekilde çalışmalı."""
        from sqlalchemy import create_engine
        from sqlalchemy.pool import StaticPool

        mem_engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool
        )
        init_database(target_engine=mem_engine, db_url="sqlite:///:memory:")
        mem_engine.dispose()
