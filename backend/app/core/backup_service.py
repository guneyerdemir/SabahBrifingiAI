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
ALLOWED_BACKUP_EXTENSIONS = {".db", ".dump"}


def _resolve_backup_dir(backup_dir: Optional[Union[str, Path]] = None, create: bool = True) -> Path:
    """
    Yedekleme dizinini çözümler. Testlerde izole geçici dizin geçirilebilir veya
    BACKUP_DIR monkeypatch edilebilir; global gerçek yedek klasörüne yazmayı engeller.
    """
    target_dir = Path(backup_dir) if backup_dir is not None else Path(BACKUP_DIR)
    if create:
        target_dir.mkdir(parents=True, exist_ok=True)
    return target_dir


def _assert_safe_backup_path(
    backup_file_path: Union[str, Path],
    allowed_root: Optional[Union[str, Path]] = None,
    expected_extension: Optional[str] = None
) -> Path:
    """
    Yedek dosya yolunu path traversal, symlink, izinli uzantı ve yetkili kök dizin
    kurallarına göre fail-closed doğrular.
    """
    raw_str = str(backup_file_path)
    if ".." in raw_str:
        raise ValueError("Güvenlik İhlali: Geçersiz yedek dosya yolu (Path traversal engellendi).")

    raw_path = Path(backup_file_path)
    if os.path.islink(str(raw_path)) or raw_path.is_symlink():
        raise ValueError("Güvenlik İhlali: Sembolik bağlantı (symlink) üzerinden yedek erişimi engellendi.")

    resolved = raw_path.resolve()

    # İzinli kök dizin denetimi (verilmişse mutlaka bu dizinin içinde olmalı)
    if allowed_root is not None:
        root_resolved = Path(allowed_root).resolve()
        if not resolved.is_relative_to(root_resolved):
            raise ValueError(
                f"Güvenlik İhlali: Yetkisiz yedek dosya yolu '{resolved}'. "
                f"Yalnızca '{root_resolved}' dizini altındaki yedeklere izin verilir."
            )

    # Uzantı denetimi
    suffix = resolved.suffix.lower()
    if suffix not in ALLOWED_BACKUP_EXTENSIONS:
        raise ValueError(
            f"Geçersiz yedek dosya uzantısı: '{suffix or '(yok)'}'. "
            f"Yalnızca {sorted(ALLOWED_BACKUP_EXTENSIONS)} uzantıları desteklenir."
        )
    if expected_extension and suffix != expected_extension.lower():
        raise ValueError(
            f"Veritabanı sürücüsü ile uyumsuz yedek dosya uzantısı: '{suffix}'. "
            f"Beklenen uzantı: '{expected_extension}'."
        )

    if not resolved.exists() or not resolved.is_file():
        raise FileNotFoundError(f"Yedek dosyası mevcut değil: {backup_file_path}")

    return resolved


def _collect_sqlite_table_counts(db_path: Path) -> Dict[str, int]:
    """SQLite veritabanındaki kullanıcı tabloları ve satır sayılarını metadata için toplar."""
    counts: Dict[str, int] = {}
    conn = sqlite3.connect(str(db_path))
    try:
        cur = conn.cursor()
        tables = [
            row[0] for row in cur.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';"
            ).fetchall()
        ]
        for tbl in sorted(tables):
            safe_tbl = tbl.replace('"', '""')
            counts[tbl] = int(cur.execute(f'SELECT COUNT(*) FROM "{safe_tbl}";').fetchone()[0])
    finally:
        conn.close()
    return counts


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
    expected_sha256: Optional[str] = None,
    allowed_root: Optional[Union[str, Path]] = None,
    expected_extension: Optional[str] = None
) -> Dict[str, Any]:
    """
    Yedek dosyasının bütünlüğünü SHA256, manifest metadata ve (varsa) veritabanı motoru
    seviyesinde denetler. Sidecar .sha256 ve .json manifest dosyaları varsa karşılaştırır.
    """
    file_path = _assert_safe_backup_path(
        backup_file_path,
        allowed_root=allowed_root,
        expected_extension=expected_extension
    )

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

    # 1.b. Yanında .json manifest dosyası varsa bütünlüğünü denetle
    manifest_path = file_path.with_name(f"{file_path.name}.json")
    manifest_data = None
    if manifest_path.exists():
        try:
            manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception as e:
            raise ValueError(f"Yedek metadata (manifest) dosyası bozuk: {str(e)}")
        manifest_sha = manifest_data.get("sha256")
        if manifest_sha and manifest_sha.lower() != actual_hash.lower():
            raise ValueError(
                f"Bütünlük Doğrulama Hatası (Manifest SHA256 Uyuşmazlığı): "
                f"Beklenen: '{manifest_sha}', Hesaplanan: '{actual_hash}'"
            )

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
        "db_integrity": db_integrity,
        "manifest": manifest_data
    }


def create_database_backup(
    custom_tag: Optional[str] = None,
    target_db_url: Optional[str] = None,
    backup_dir: Optional[Union[str, Path]] = None
) -> Dict[str, Any]:
    """
    Çalışan veritabanının anlık, tutarlı ve atomik bir yedeğini alır.
    Otomatik SHA256 ve manifest yan dosyalarını üretir.
    """
    target_dir = _resolve_backup_dir(backup_dir, create=True)
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    tag = f"_{custom_tag}" if custom_tag else ""
    db_url = target_db_url or settings.DATABASE_URL

    if "sqlite" in db_url:
        db_path_str = db_url.replace("sqlite:///", "")
        db_path = Path(db_path_str)
        if not db_path.exists():
            raise FileNotFoundError(f"Veritabanı dosyası bulunamadı: {db_path}")

        backup_filename = f"sabah_brifingi_backup_{timestamp}{tag}.db"
        target_file = target_dir / backup_filename

        # SQLite Online Backup API (Canlı çalışan DB'yi kilitlemeden ve bozmadan kopyalar)
        src_conn = sqlite3.connect(str(db_path))
        dst_conn = sqlite3.connect(str(target_file))
        with dst_conn:
            src_conn.backup(dst_conn, pages=100, sleep=0.01)
        dst_conn.close()
        src_conn.close()

        checksum = calculate_sha256(target_file)
        file_size = target_file.stat().st_size
        table_counts = _collect_sqlite_table_counts(target_file)

        # Yan dosya olarak .sha256 ve manifest kaydet
        sidecar_sha = target_dir / f"{backup_filename}.sha256"
        sidecar_sha.write_text(f"{checksum}  {backup_filename}\n", encoding="utf-8")

        created_at = datetime.utcnow().isoformat()
        manifest = {
            "filename": backup_filename,
            "type": "SQLITE_HOT_BACKUP",
            "size_bytes": file_size,
            "sha256": checksum,
            "created_at": created_at,
            "tag": custom_tag,
            "table_counts": table_counts,
            "total_records": sum(table_counts.values())
        }
        (target_dir / f"{backup_filename}.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        return {
            "status": "SUCCESS",
            "type": "SQLITE_HOT_BACKUP",
            "backup_file": str(target_file),
            "filename": backup_filename,
            "size_bytes": file_size,
            "sha256": checksum,
            "table_counts": table_counts,
            "created_at": created_at
        }

    elif "postgresql" in db_url:
        backup_filename = f"sabah_brifingi_pg_backup_{timestamp}{tag}.dump"
        target_file = target_dir / backup_filename
        cmd = ["pg_dump", "-Fc", db_url, "-f", str(target_file)]
        subprocess.run(cmd, check=True)
        checksum = calculate_sha256(target_file)
        file_size = target_file.stat().st_size

        sidecar_sha = target_dir / f"{backup_filename}.sha256"
        sidecar_sha.write_text(f"{checksum}  {backup_filename}\n", encoding="utf-8")

        created_at = datetime.utcnow().isoformat()
        manifest = {
            "filename": backup_filename,
            "type": "POSTGRES_PG_DUMP",
            "size_bytes": file_size,
            "sha256": checksum,
            "created_at": created_at,
            "tag": custom_tag
        }
        (target_dir / f"{backup_filename}.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        return {
            "status": "SUCCESS",
            "type": "POSTGRES_PG_DUMP",
            "backup_file": str(target_file),
            "filename": backup_filename,
            "size_bytes": file_size,
            "sha256": checksum,
            "created_at": created_at
        }
    else:
        raise NotImplementedError(f"Desteklenmeyen veritabanı sürücüsü: {db_url}")


def restore_database_backup(
    backup_file_path: str,
    target_db_url: Optional[str] = None,
    expected_sha256: Optional[str] = None,
    backup_dir: Optional[Union[str, Path]] = None,
    allowed_backup_dir: Optional[Union[str, Path]] = None
) -> Dict[str, Any]:
    """
    Belirtilen yedekten veritabanını geri yükler.
    Güvenlik ilkeleri:
    1. Path traversal, symlink, yetkili yedek dizini ve dosya uzantısı doğrulanır.
    2. Geri yükleme başlamadan önce yedek dosyasının bütünlüğü (SHA256, manifest & DB integrity) doğrulanır.
    3. Mevcut canlı veritabanının otomatik 'PRE_RESTORE_SAFETY' güvenlik kopyası alınır.
    4. SQLite ve PostgreSQL için kurumsal restore akışı uygulanır.
    """
    db_url = target_db_url or settings.DATABASE_URL
    if "sqlite" in db_url:
        expected_ext = ".db"
    elif "postgresql" in db_url:
        expected_ext = ".dump"
    else:
        raise NotImplementedError(f"Desteklenmeyen veritabanı sürücüsü: {db_url}")

    # 1. Yol, uzantı ve bütünlük kontrolü (hatalı/bozuk/yetkisiz dosya işlem başlamadan reddedilir)
    source_path = _assert_safe_backup_path(
        backup_file_path,
        allowed_root=allowed_backup_dir,
        expected_extension=expected_ext
    )
    integrity_res = verify_backup_integrity(
        source_path,
        expected_sha256=expected_sha256,
        allowed_root=allowed_backup_dir,
        expected_extension=expected_ext
    )

    # 2. Güvenlik önlemi: Mevcut canlı DB'nin anlık yedeğini al (Pre-Restore Snapshot)
    snapshot_dir = backup_dir if backup_dir is not None else allowed_backup_dir
    pre_restore_backup = create_database_backup(
        custom_tag="PRE_RESTORE_SAFETY",
        target_db_url=db_url,
        backup_dir=snapshot_dir
    )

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

        restored_counts = _collect_sqlite_table_counts(live_db_path)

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
            "table_counts": restored_counts,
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


def list_available_backups(backup_dir: Optional[Union[str, Path]] = None) -> List[Dict[str, Any]]:
    """Mevcut SQLite (.db) ve PostgreSQL (.dump) yedeklerini listeler."""
    target_dir = _resolve_backup_dir(backup_dir, create=False)
    if not target_dir.exists():
        return []

    backups = []
    patterns = ["sabah_brifingi_*.db", "sabah_brifingi_*.dump"]
    all_files = []
    for pat in patterns:
        all_files.extend(target_dir.glob(pat))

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


def rotate_old_backups(
    keep_days: int = 30,
    keep_min_count: int = 3,
    backup_dir: Optional[Union[str, Path]] = None
) -> int:
    """
    Belirtilen gün sayısından daha eski yedekleri temizler.
    Güvenlik Korumaları:
    1. 'PRE_RESTORE_SAFETY' emniyet yedekleri asla silinmez.
    2. En az 'keep_min_count' adet yedek sistemde tutulur (toptan silinme engeli).
    """
    target_dir = _resolve_backup_dir(backup_dir, create=False)
    if not target_dir.exists():
        return 0

    cutoff = datetime.utcnow() - timedelta(days=keep_days)
    deleted_count = 0

    all_backups = sorted(
        [f for f in target_dir.glob("sabah_brifingi_*.*") if f.suffix in (".db", ".dump")],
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
            (target_dir / f"{f.name}.sha256").unlink(missing_ok=True)
            (target_dir / f"{f.name}.json").unlink(missing_ok=True)
            deleted_count += 1

    return deleted_count
