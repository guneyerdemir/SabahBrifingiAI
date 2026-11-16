"""
Sabah Brifingi AI — Felaket Kurtarma, SHA256 Bütünlük ve Kurumsal Yedekleme Test Paketi (FAZ 8)
"""
import os
import sqlite3
import subprocess
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest

from backend.app.core.config import settings
from backend.app.core.backup_service import (
    calculate_sha256,
    verify_backup_integrity,
    create_database_backup,
    restore_database_backup,
    list_available_backups,
    rotate_old_backups,
    BACKUP_DIR
)


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    db_file = tmp_path / "live_app.db"
    conn = sqlite3.connect(str(db_file))
    conn.execute("CREATE TABLE users (id INT PRIMARY KEY, username TEXT);")
    conn.execute("INSERT INTO users VALUES (1, 'yonetici');")
    conn.commit()
    conn.close()

    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite:///{db_file}")
    yield db_file


class TestBackupIntegrityAndChecksums:
    """SHA256 ve veritabanı bütünlük kontrol testleri."""

    def test_sha256_calculation_and_sidecar(self, temp_db):
        res = create_database_backup(custom_tag="SHA_TEST")
        backup_path = Path(res["backup_file"])
        sidecar_path = Path(f"{res['backup_file']}.sha256")
        manifest_path = Path(f"{res['backup_file']}.json")

        assert backup_path.exists()
        assert sidecar_path.exists()
        assert manifest_path.exists()

        # Sidecar içeriğini doğrula
        sidecar_content = sidecar_path.read_text(encoding="utf-8").strip()
        assert res["sha256"] in sidecar_content

        # verify_backup_integrity ile doğrula
        integrity = verify_backup_integrity(backup_path)
        assert integrity["valid"] is True
        assert integrity["sha256"] == res["sha256"]
        assert integrity["db_integrity"] == "ok"

    def test_corrupted_sha256_sidecar_rejected(self, temp_db):
        res = create_database_backup(custom_tag="TAMPER_TEST")
        backup_path = Path(res["backup_file"])
        sidecar_path = Path(f"{res['backup_file']}.sha256")

        # Sidecar hash'ini kasıtlı olarak boz
        sidecar_path.write_text("0000000000000000000000000000000000000000000000000000000000000000  bad.db")

        with pytest.raises(ValueError) as exc:
            verify_backup_integrity(backup_path)
        assert "SHA256 Uyuşmazlığı" in str(exc.value)

    def test_restore_rejected_if_file_tampered(self, temp_db):
        res = create_database_backup(custom_tag="TAMPER_RESTORE")
        backup_path = Path(res["backup_file"])

        # Dosya içeriğini byte seviyesinde değiştir (tampering)
        with open(backup_path, "ab") as f:
            f.write(b"EXTRANEOUS_CORRUPTED_BYTES")

        # Geri yükleme hash uyuşmazlığı nedeniyle reddedilmeli
        with pytest.raises(ValueError):
            restore_database_backup(str(backup_path))


class TestDisasterRecoveryAndRestoreFlow:
    """Felaket kurtarma ve pre-restore güvenlik anlık görüntüsü testleri."""

    def test_pre_restore_safety_snapshot_taken(self, temp_db):
        # 1. Başlangıç yedeğini al
        init_backup = create_database_backup(custom_tag="RESTORE_POINT")

        # 2. Canlı veritabanına yeni kayıt ekle
        conn = sqlite3.connect(str(temp_db))
        conn.execute("INSERT INTO users VALUES (2, 'yeni_kullanici');")
        conn.commit()
        conn.close()

        # 3. Eski yedeğe geri dön
        restore_res = restore_database_backup(init_backup["backup_file"])
        assert restore_res["status"] == "RESTORED"
        assert "PRE_RESTORE_SAFETY" in restore_res["safety_snapshot"]
        assert Path(restore_res["safety_snapshot"]).exists()

        # 4. Veritabanının eski haline döndüğünü doğrula (id=2 olmamalı)
        conn2 = sqlite3.connect(str(temp_db))
        rows = conn2.execute("SELECT id FROM users;").fetchall()
        conn2.close()
        assert len(rows) == 1
        assert rows[0][0] == 1

    def test_path_traversal_rejected(self):
        with pytest.raises(ValueError) as exc:
            restore_database_backup("../../etc/shadow")
        assert "Path traversal" in str(exc.value)

    def test_postgres_restore_command_execution(self, monkeypatch):
        """PostgreSQL pg_restore komutunun doğru argümanlarla çağrıldığını doğrula."""
        fake_pg_url = "postgresql://user:pass@localhost:5432/sabah_db"
        monkeypatch.setattr(settings, "DATABASE_URL", fake_pg_url)

        # Sahte dump dosyası
        dummy_dump = BACKUP_DIR / "test_fake.dump"
        dummy_dump.write_bytes(b"PG_DUMP_BINARY_DATA")

        with patch("backend.app.core.backup_service.create_database_backup") as mock_backup, \
             patch("backend.app.core.backup_service.subprocess.run") as mock_run:
            
            mock_backup.return_value = {
                "backup_file": str(BACKUP_DIR / "pre_restore.dump"),
                "filename": "pre_restore.dump"
            }
            mock_run.return_value = MagicMock(returncode=0, stderr="")

            res = restore_database_backup(str(dummy_dump))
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

        # Temizle
        dummy_dump.unlink(missing_ok=True)


class TestBackupRetentionAndSafetyRules:
    """Yedekleme saklama politikası ve emniyet kuralları testleri."""

    def test_pre_restore_safety_backups_never_deleted_by_rotation(self, tmp_path, monkeypatch):
        # Sahte yedek dosyaları oluştur
        f1 = BACKUP_DIR / "sabah_brifingi_backup_20200101_000000.db"
        f1.write_text("old1")
        f2 = BACKUP_DIR / "sabah_brifingi_backup_20200102_000000_PRE_RESTORE_SAFETY.db"
        f2.write_text("safety")
        f3 = BACKUP_DIR / "sabah_brifingi_backup_20261116_000000.db"
        f3.write_text("new1")
        f4 = BACKUP_DIR / "sabah_brifingi_backup_20261116_010000.db"
        f4.write_text("new2")
        f5 = BACKUP_DIR / "sabah_brifingi_backup_20261116_020000.db"
        f5.write_text("new3")

        # 30 günden eski olanları temizle
        deleted = rotate_old_backups(keep_days=30, keep_min_count=2)

        # PRE_RESTORE_SAFETY yedeği 2020 tarihli olsa dahi silinmemeli
        assert f2.exists()

        # Temizle
        for f in [f1, f2, f3, f4, f5]:
            f.unlink(missing_ok=True)
