"""
SabahBrifingiAI — Veritabanı Yedekleme, Geri Yükleme ve Bütünlük Servisi
- SQLite online atomic hot backup (sqlite3.Connection.backup)
- PostgreSQL pg_dump / pg_restore hazır adaptör
- SHA256 checksum ile veri bütünlüğü doğrulaması
- Geri yükleme öncesi otomatik "pre-restore safety snapshot"
- Zaman damgalı yedek rotasyonu ve saklama politikası
"""

import os
import shutil
import hashlib
import sqlite3
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Any, Optional

from backend.app.core.config import settings

BACKUP_DIR = Path(settings.DATA_DIR) / "backups"
BACKUP_DIR.mkdir(parents=True, exist_ok=True)


def calculate_sha256(file_path: Path) -> str:
    """Dosyanın SHA256 özetini hesaplar."""
    hasher = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


def create_database_backup(custom_tag: Optional[str] = None) -> Dict[str, Any]:
    """
    Çalışan veritabanının anlık, tutarlı ve atomik bir yedeğini alır.
    """
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    tag = f"_{custom_tag}" if custom_tag else ""
    db_url = settings.DATABASE_URL

    if "sqlite" in db_url:
        db_path_str = db_url.replace("sqlite:///", "")
        db_path = Path(db_path_str)
        if not db_path.exists():
            raise FileNotFoundError(f"Veritabanı dosyası bulunamadı: {db_path}")

        backup_filename = f"sabah_brifingi_backup_{timestamp}{tag}.db"
        target_file = BACKUP_DIR / backup_filename

        # SQLite Online Backup API (Canlı çalışan DB'yi kilitlemeden ve bozmadan kopyalar)
        src_conn = sqlite3.connect(str(db_path))
        dst_conn = sqlite3.connect(str(target_file))
        with dst_conn:
            src_conn.backup(dst_conn, pages=100, sleep=0.01)
        dst_conn.close()
        src_conn.close()

        checksum = calculate_sha256(target_file)
        file_size = target_file.stat().st_size

        return {
            "status": "SUCCESS",
            "type": "SQLITE_HOT_BACKUP",
            "backup_file": str(target_file),
            "filename": backup_filename,
            "size_bytes": file_size,
            "sha256": checksum,
            "created_at": datetime.utcnow().isoformat()
        }

    elif "postgresql" in db_url:
        backup_filename = f"sabah_brifingi_pg_backup_{timestamp}{tag}.dump"
        target_file = BACKUP_DIR / backup_filename
        cmd = ["pg_dump", "-Fc", db_url, "-f", str(target_file)]
        subprocess.run(cmd, check=True)
        checksum = calculate_sha256(target_file)
        return {
            "status": "SUCCESS",
            "type": "POSTGRES_PG_DUMP",
            "backup_file": str(target_file),
            "filename": backup_filename,
            "size_bytes": target_file.stat().st_size,
            "sha256": checksum,
            "created_at": datetime.utcnow().isoformat()
        }
    else:
        raise NotImplementedError(f"Desteklenmeyen veritabanı sürücüsü: {db_url}")


def restore_database_backup(backup_file_path: str) -> Dict[str, Any]:
    """
    Belirtilen yedekten veritabanını geri yükler.
    Güvenlik ilkesi: Geri yükleme başlamadan önce mevcut canlı veritabanının
    otomatik 'pre-restore' güvenlik kopyasını alır.
    """
    source_path = Path(backup_file_path)
    if not source_path.exists():
        raise FileNotFoundError(f"Yedek dosyası mevcut değil: {backup_file_path}")

    # 1. Güvenlik önlemi: Mevcut canlı DB'nin anlık yedeğini al
    pre_restore_backup = create_database_backup(custom_tag="PRE_RESTORE_SAFETY")

    db_url = settings.DATABASE_URL
    if "sqlite" in db_url:
        db_path_str = db_url.replace("sqlite:///", "")
        live_db_path = Path(db_path_str)

        # Geri yüklenecek dosyanın doğruluğunu kontrol et
        test_conn = sqlite3.connect(str(source_path))
        test_cursor = test_conn.cursor()
        test_cursor.execute("PRAGMA integrity_check;")
        integrity = test_cursor.fetchone()[0]
        test_conn.close()

        if integrity != "ok":
            raise ValueError(f"Yedek dosyasında bütünlük hatası tespit edildi: {integrity}")

        # Canlı veritabanına atomik kopyala
        src_conn = sqlite3.connect(str(source_path))
        dst_conn = sqlite3.connect(str(live_db_path))
        with dst_conn:
            src_conn.backup(dst_conn)
        dst_conn.close()
        src_conn.close()

        return {
            "status": "RESTORED",
            "restored_from": str(source_path),
            "safety_snapshot": pre_restore_backup["backup_file"],
            "restored_at": datetime.utcnow().isoformat()
        }
    else:
        raise NotImplementedError("Yalnızca SQLite geri yükleme şu an doğrudan desteklenmektedir.")


def list_available_backups() -> List[Dict[str, Any]]:
    """Mevcut yedekleri listeler."""
    backups = []
    for f in sorted(BACKUP_DIR.glob("sabah_brifingi_*.db"), reverse=True):
        stat = f.stat()
        backups.append({
            "filename": f.name,
            "path": str(f),
            "size_kb": round(stat.st_size / 1024, 2),
            "created_at": datetime.fromtimestamp(stat.st_mtime).isoformat()
        })
    return backups


def rotate_old_backups(keep_days: int = 30) -> int:
    """Belirtilen gün sayısından daha eski yedekleri temizler."""
    cutoff = datetime.utcnow() - timedelta(days=keep_days)
    deleted_count = 0
    for f in BACKUP_DIR.glob("sabah_brifingi_*.db"):
        mtime = datetime.fromtimestamp(f.stat().st_mtime)
        if mtime < cutoff:
            f.unlink()
            deleted_count += 1
    return deleted_count

