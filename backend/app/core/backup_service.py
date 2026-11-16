"""
SabahBrifingiAI — Veritabanı Yedekleme, Geri Yükleme ve Felaket Kurtarma Servisi (FAZ 8)
- SQLite online atomic hot backup (sqlite3.Connection.backup)
- PostgreSQL pg_dump ve pg_restore kurumsal adaptörü
- SHA256 checksum ile veri bütünlüğü ve imza doğrulaması
- Geri yükleme öncesi otomatik "pre-restore safety snapshot"
- Güvenli yedek rotasyonu ve silme koruması
"""

import os
import json
import shutil
import hashlib
import sqlite3
import subprocess
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Any, Optional, Union

from backend.app.core.config import settings

logger = logging.getLogger("sabahbrifingi.backup_service")

BACKUP_DIR = Path(settings.DATA_DIR) / "backups"
BACKUP_DIR.mkdir(parents=True, exist_ok=True)


def calculate_sha256(file_path: Union[str, Path]) -> str:
    """Dosyanın SHA256 özetini (checksum) hesaplar."""
    hasher = hashlib.sha256()
    target = Path(file_path)
    if not target.exists() or not target.is_file():
        raise FileNotFoundError(f"Özet hesaplanacak dosya bulunamadı: {file_path}")
    with open(target, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


def verify_backup_integrity(
    backup_file_path: Union[str, Path],
    expected_sha256: Optional[str] = None
) -> Dict[str, Any]:
    """
    Yedek dosyasının bütünlüğünü SHA256 ve (varsa) veritabanı motoru seviyesinde denetler.
    Sidecar .sha256 dosyası varsa otomatik karşılaştırır.
    """
    file_path = Path(backup_file_path).resolve()
    if not file_path.exists() or not file_path.is_file():
        raise FileNotFoundError(f"Yedek dosyası bulunamadı: {file_path}")

    actual_hash = calculate_sha256(file_path)

    # 1. Yanında .sha256 uzantılı kontrol dosyası varsa oku
    sidecar_path = file_path.with_name(f"{file_path.name}.sha256")
    sidecar_hash = None
    if sidecar_path.exists():
        try:
            content = sidecar_path.read_text(encoding="utf-8").strip()
            # "hash  filename" veya salt "hash" formatı desteği
            sidecar_hash = content.split()[0].strip()
        except Exception as e:
            logger.warning("Sidecar .sha256 dosyası okunamadı: %s", str(e))

    # Beklenen hash kontrolü
    target_hash = expected_sha256 or sidecar_hash
    if target_hash and target_hash.lower() != actual_hash.lower():
        raise ValueError(
            f"Bütünlük Doğrulama Hatası (SHA256 Uyuşmazlığı): "
            f"Beklenen: '{target_hash}', Hesaplanan: '{actual_hash}'"
        )

    # 2. SQLite için PRAGMA integrity_check
    db_integrity = "not_checked"
    if file_path.suffix.lower() == ".db":
        try:
            conn = sqlite3.connect(str(file_path))
            cur = conn.cursor()
            cur.execute("PRAGMA integrity_check;")
            res = cur.fetchone()[0]
            conn.close()
            if res != "ok":
                raise ValueError(f"SQLite PRAGMA bütünlük hatası: {res}")
            db_integrity = "ok"
        except sqlite3.DatabaseError as de:
            raise ValueError(f"SQLite veritabanı dosyası bozuk veya geçersiz: {str(de)}")

    return {
        "valid": True,
        "file": str(file_path),
        "sha256": actual_hash,
        "size_bytes": file_path.stat().st_size,
        "db_integrity": db_integrity
    }


def create_database_backup(
    custom_tag: Optional[str] = None,
    target_db_url: Optional[str] = None
) -> Dict[str, Any]:
    """
    Çalışan veritabanının anlık, tutarlı ve atomik bir yedeğini alır.
    Otomatik SHA256 ve manifest yan dosyalarını üretir.
    """
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    tag = f"_{custom_tag}" if custom_tag else ""
    db_url = target_db_url or settings.DATABASE_URL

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

        # Yan dosya olarak .sha256 ve manifest kaydet
        sidecar_sha = BACKUP_DIR / f"{backup_filename}.sha256"
        sidecar_sha.write_text(f"{checksum}  {backup_filename}\n", encoding="utf-8")

        manifest = {
            "filename": backup_filename,
            "type": "SQLITE_HOT_BACKUP",
            "size_bytes": file_size,
            "sha256": checksum,
            "created_at": datetime.utcnow().isoformat(),
            "tag": custom_tag
        }
        (BACKUP_DIR / f"{backup_filename}.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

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
        file_size = target_file.stat().st_size

        sidecar_sha = BACKUP_DIR / f"{backup_filename}.sha256"
        sidecar_sha.write_text(f"{checksum}  {backup_filename}\n", encoding="utf-8")

        return {
            "status": "SUCCESS",
            "type": "POSTGRES_PG_DUMP",
            "backup_file": str(target_file),
            "filename": backup_filename,
            "size_bytes": file_size,
            "sha256": checksum,
            "created_at": datetime.utcnow().isoformat()
        }
    else:
        raise NotImplementedError(f"Desteklenmeyen veritabanı sürücüsü: {db_url}")


def restore_database_backup(
    backup_file_path: str,
    target_db_url: Optional[str] = None,
    expected_sha256: Optional[str] = None
) -> Dict[str, Any]:
    """
    Belirtilen yedekten veritabanını geri yükler.
    Güvenlik ilkeleri:
    1. Geri yükleme başlamadan önce yedek dosyasının bütünlüğü (SHA256 & DB integrity) doğrulanır.
    2. Mevcut canlı veritabanının otomatik 'PRE_RESTORE_SAFETY' güvenlik kopyası alınır.
    3. SQLite ve PostgreSQL için kurumsal restore akışı uygulanır.
    """
    # Path traversal engeli (dosya sistemi çağrısından önce kontrol edilmeli)
    if ".." in str(backup_file_path):
        raise ValueError("Güvenlik İhlali: Geçersiz yedek dosya yolu (Path traversal engellendi).")

    source_path = Path(backup_file_path).resolve()
    if not source_path.exists() or not source_path.is_file():
        raise FileNotFoundError(f"Yedek dosyası mevcut değil: {backup_file_path}")

    # 1. Bütünlük kontrolü (Dosya bozuk veya hash uyuşmazlığı varsa işlem başlamadan durdurulur)
    integrity_res = verify_backup_integrity(source_path, expected_sha256=expected_sha256)

    # 2. Güvenlik önlemi: Mevcut canlı DB'nin anlık yedeğini al (Pre-Restore Snapshot)
    db_url = target_db_url or settings.DATABASE_URL
    pre_restore_backup = create_database_backup(custom_tag="PRE_RESTORE_SAFETY", target_db_url=db_url)

    if "sqlite" in db_url:
        db_path_str = db_url.replace("sqlite:///", "")
        live_db_path = Path(db_path_str)

        # Canlı veritabanına atomik kopyala (sqlite3 backup API)
        src_conn = sqlite3.connect(str(source_path))
        dst_conn = sqlite3.connect(str(live_db_path))
        with dst_conn:
            src_conn.backup(dst_conn)
        dst_conn.close()
        src_conn.close()

        logger.info(
            "SQLite veritabanı başarıyla geri yüklendi. Kaynak: %s | Snapshot: %s",
            source_path.name, pre_restore_backup["filename"]
        )

        return {
            "status": "RESTORED",
            "type": "SQLITE_RESTORE",
            "restored_from": str(source_path),
            "sha256_verified": integrity_res["sha256"],
            "safety_snapshot": pre_restore_backup["backup_file"],
            "restored_at": datetime.utcnow().isoformat()
        }

    elif "postgresql" in db_url:
        # Kurumsal PostgreSQL pg_restore akışı
        cmd = [
            "pg_restore",
            "--clean",
            "--if-exists",
            "--no-owner",
            "--no-privileges",
            "-d", db_url,
            str(source_path)
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            logger.error("PostgreSQL pg_restore hatası: %s", proc.stderr)
            raise RuntimeError(
                f"PostgreSQL geri yükleme başarısız oldu (Çıkış Kodu: {proc.returncode}): {proc.stderr}"
            )

        logger.info(
            "PostgreSQL veritabanı başarıyla geri yüklendi. Kaynak: %s | Snapshot: %s",
            source_path.name, pre_restore_backup["filename"]
        )

        return {
            "status": "RESTORED",
            "type": "POSTGRES_PG_RESTORE",
            "restored_from": str(source_path),
            "sha256_verified": integrity_res["sha256"],
            "safety_snapshot": pre_restore_backup["backup_file"],
            "restored_at": datetime.utcnow().isoformat()
        }
    else:
        raise NotImplementedError(f"Desteklenmeyen veritabanı sürücüsü: {db_url}")


def list_available_backups() -> List[Dict[str, Any]]:
    """Mevcut SQLite (.db) ve PostgreSQL (.dump) yedeklerini listeler."""
    backups = []
    patterns = ["sabah_brifingi_*.db", "sabah_brifingi_*.dump"]
    all_files = []
    for pat in patterns:
        all_files.extend(BACKUP_DIR.glob(pat))

    for f in sorted(all_files, key=lambda x: x.stat().st_mtime, reverse=True):
        stat = f.stat()
        is_safety = "PRE_RESTORE_SAFETY" in f.name
        backups.append({
            "filename": f.name,
            "path": str(f),
            "type": "SQLITE" if f.suffix == ".db" else "POSTGRES",
            "size_kb": round(stat.st_size / 1024, 2),
            "is_safety_snapshot": is_safety,
            "created_at": datetime.fromtimestamp(stat.st_mtime).isoformat()
        })
    return backups


def rotate_old_backups(keep_days: int = 30, keep_min_count: int = 3) -> int:
    """
    Belirtilen gün sayısından daha eski yedekleri temizler.
    Güvenlik Korumaları:
    1. 'PRE_RESTORE_SAFETY' emniyet yedekleri asla silinmez.
    2. En az 'keep_min_count' adet yedek sistemde tutulur (toptan silinme engeli).
    """
    cutoff = datetime.utcnow() - timedelta(days=keep_days)
    deleted_count = 0

    all_backups = sorted(
        [f for f in BACKUP_DIR.glob("sabah_brifingi_*.*") if f.suffix in (".db", ".dump")],
        key=lambda x: x.stat().st_mtime,
        reverse=True
    )

    # Güvenlik eşiği: Toplam yedek sayısı minimum sınırın altındaysa silme yapma
    if len(all_backups) <= keep_min_count:
        return 0

    # Silinebilir adaylar (en yeni keep_min_count hariç tutulur)
    candidates = all_backups[keep_min_count:]

    for f in candidates:
        # Pre-restore safety kopyaları korunur
        if "PRE_RESTORE_SAFETY" in f.name:
            continue

        mtime = datetime.fromtimestamp(f.stat().st_mtime)
        if mtime < cutoff:
            f.unlink(missing_ok=True)
            # İlgili yan dosyaları da temizle (.sha256 ve .json)
            (BACKUP_DIR / f"{f.name}.sha256").unlink(missing_ok=True)
            (BACKUP_DIR / f"{f.name}.json").unlink(missing_ok=True)
            deleted_count += 1

    return deleted_count
