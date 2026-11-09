"""
SabahBrifingiAI — Klasör Dinleme ve Otomatik İçe Aktarma Servisi (Folder Watcher Service)
Kullanıcının belirlediği yerel klasörü (ERP export/dosya havuzu) izler.
Gelen dosyaların tipini (Perakende vs Üretim) akıllıca tespit ederek ilgili modüle
aktarır, verilerin birbirine karışmasını engeller ve işlenen dosyaları arşivler.
"""

import os
import json
import shutil
import logging
from pathlib import Path
from datetime import datetime, time
from typing import Dict, List, Any, Optional, Tuple

import pandas as pd
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.models.base import SessionLocal
from backend.app.adapters.retail_excel_adapter import RetailExcelAdapter, RETAIL_SYNONYMS, normalize_column_name
from backend.app.adapters.excel_adapter import ExcelAdapter, SYNONYMS as MFG_SYNONYMS, normalize_text_key

logger = logging.getLogger(__name__)

CONFIG_PATH = settings.STORAGE_DIR / "folder_watcher_config.json"


class FolderWatcherService:
    @staticmethod
    def get_config() -> Dict[str, Any]:
        """Klasör dinleme yapılandırmasını döner."""
        default_folder = str(settings.STORAGE_DIR / "inbox")
        defaults = {
            "watch_folder": default_folder,
            "auto_import_enabled": True,
            "schedule_type": "DAILY_TIME", # "DAILY_TIME" veya "INTERVAL"
            "daily_time": "07:30",
            "interval_minutes": 30,
            "last_run_at": None,
            "archive_processed": True
        }

        if not CONFIG_PATH.exists():
            FolderWatcherService.save_config(defaults)
            return defaults

        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                defaults.update(data)
                return defaults
        except Exception as e:
            logger.error(f"Config okuma hatası: {e}")
            return defaults

    @staticmethod
    def save_config(config: Dict[str, Any]) -> bool:
        """Klasör dinleme yapılandırmasını kaydeder."""
        try:
            CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
            
            # Dinlenecek klasör yoksa oluştur
            folder = Path(config.get("watch_folder", ""))
            if folder and not folder.exists():
                folder.mkdir(parents=True, exist_ok=True)
                (folder / "arsiv").mkdir(exist_ok=True)
                (folder / "hatali").mkdir(exist_ok=True)

            return True
        except Exception as e:
            logger.error(f"Config kaydetme hatası: {e}")
            return False

    @staticmethod
    def detect_file_module(file_path: Path) -> str:
        """
        Dosyanın içeriğindeki kolonlara ve dosya adına göre hedef modülü belirler.
        Döner: 'RETAIL' veya 'MANUFACTURING' (veya 'UNKNOWN')
        """
        fn_lower = file_path.name.lower()

        # 1. Dosya adı ipuçları
        retail_keywords = ["perakende", "sarkuteri", "retail", "magaza", "sube", "kasa", "pos", "satis", "tezgah", "fire"]
        mfg_keywords = ["uretim", "fabrika", "mfg", "durus", "makine", "tezgah_is", "vardiya", "siparis", "isemri", "sarfiyat"]

        name_retail_score = sum(1 for k in retail_keywords if k in fn_lower)
        name_mfg_score = sum(1 for k in mfg_keywords if k in fn_lower)

        # 2. Dosya içi kolon analizi
        try:
            if file_path.suffix.lower() in [".xlsx", ".xls"]:
                df = pd.read_excel(file_path, nrows=5)
            elif file_path.suffix.lower() == ".csv":
                try:
                    df = pd.read_csv(file_path, nrows=5, sep=None, engine='python')
                except Exception:
                    df = pd.read_csv(file_path, nrows=5)
            else:
                return "UNKNOWN"

            cols = [normalize_column_name(c) for c in df.columns]

            retail_col_matches = 0
            for col in cols:
                for std_k, syns in RETAIL_SYNONYMS.items():
                    if any(syn in col for syn in syns):
                        retail_col_matches += 1
                        break

            mfg_col_matches = 0
            for col in cols:
                for std_k, syns in MFG_SYNONYMS.items():
                    if any(syn in col for syn in syns):
                        mfg_col_matches += 1
                        break

            # Ağırlıklı karar
            total_retail = retail_col_matches + (name_retail_score * 2)
            total_mfg = mfg_col_matches + (name_mfg_score * 2)

            if total_retail > total_mfg:
                return "RETAIL"
            elif total_mfg > total_retail:
                return "MANUFACTURING"
            else:
                return "RETAIL" if name_retail_score >= name_mfg_score else "MANUFACTURING"

        except Exception as e:
            logger.warning(f"Sütun tespit hatası {file_path.name}: {e}")
            if name_retail_score > name_mfg_score:
                return "RETAIL"
            return "MANUFACTURING"

    @staticmethod
    def scan_and_import() -> Dict[str, Any]:
        """
        Tanımlı klasörü tarar, dosyaları ayrıştırır, doğru modüle aktarır ve arşivler.
        """
        cfg = FolderWatcherService.get_config()
        watch_dir = Path(cfg.get("watch_folder", settings.STORAGE_DIR / "inbox"))

        if not watch_dir.exists():
            watch_dir.mkdir(parents=True, exist_ok=True)

        archive_dir = watch_dir / "arsiv"
        error_dir = watch_dir / "hatali"
        archive_dir.mkdir(exist_ok=True)
        error_dir.mkdir(exist_ok=True)

        # Desteklenen dosyaları listele
        valid_extensions = {".xlsx", ".xls", ".csv"}
        files = [
            f for f in watch_dir.iterdir()
            if f.is_file() and f.suffix.lower() in valid_extensions and not f.name.startswith("~")
        ]

        if not files:
            return {
                "success": True,
                "message": "İzlenen klasörde işlenecek yeni dosya bulunamadı.",
                "imported_count": 0,
                "files_processed": []
            }

        db = SessionLocal()
        results = []
        imported_count = 0

        try:
            for file_path in files:
                target_module = FolderWatcherService.detect_file_module(file_path)
                file_ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                dest_archive_name = f"{file_path.stem}_{file_ts}{file_path.suffix}"

                try:
                    if target_module == "RETAIL":
                        # Perakende İçe Aktarımı
                        from backend.app.models.retail import RetailTenant, Branch
                        ret_tenant = db.query(RetailTenant).filter_by(id="T-RET").first() or db.query(RetailTenant).first()
                        tenant_id = ret_tenant.id if ret_tenant else "T-RET"

                        # Şube tespiti (İlk aktif şube veya Kadıköy)
                        branch = db.query(Branch).filter_by(tenant_id=tenant_id, is_active=True).first()
                        branch_id = branch.id if branch else "BR-KDK"

                        preview = RetailExcelAdapter.parse_and_validate(Path(file_path))
                        if preview.get("valid_rows_count", 0) == 0:
                            raise ValueError(f"Perakende dosyasında geçerli satır bulunamadı: {preview.get('error_rows')}")

                        commit_res = RetailExcelAdapter.commit_to_database(
                            db=db,
                            parsed_preview=preview,
                            tenant_id=tenant_id,
                            branch_id=branch_id,
                            imported_by="AUTO_FOLDER_WATCHER"
                        )
                        rows_saved = commit_res.get("created_items_count", preview.get("valid_rows_count", 0))
                        imported_count += 1

                        # Başarılı ise arşivle
                        shutil.move(str(file_path), str(archive_dir / dest_archive_name))
                        results.append({
                            "filename": file_path.name,
                            "module": "Şarküteri / Perakende",
                            "status": "BAŞARILI",
                            "records": rows_saved,
                            "target_date": preview.get("date_range", "Bilinmiyor")
                        })

                    else:
                        # Üretim İçe Aktarımı
                        adapter = ExcelAdapter(file_path)
                        from backend.app.models.production import Tenant, UploadBatch
                        tenant = db.query(Tenant).first()
                        if tenant:
                            existing_b = db.query(UploadBatch).filter_by(
                                tenant_id=tenant.id,
                                file_hash=adapter.file_hash
                            ).first()
                            if existing_b:
                                logger.info(f"Mükerrer üretim dosyası atlandı: {file_path.name}")
                                shutil.move(str(file_path), str(archive_dir / dest_archive_name))
                                results.append({
                                    "filename": file_path.name,
                                    "module": "Üretim Fabrikası",
                                    "status": "ATLANDI (MÜKERRER)",
                                    "records": 0,
                                    "target_date": "Daha önce işlenmiş"
                                })
                                continue

                        preview = ExcelAdapter.parse_and_preview(str(file_path))
                        if not preview.get("valid_rows"):
                            raise ValueError(f"Üretim dosyasında geçerli satır bulunamadı: {preview.get('errors')}")

                        commit_res = ExcelAdapter.commit_parsed_data(
                            parsed_rows=preview["valid_rows"],
                            file_path=str(file_path),
                            user="AUTO_FOLDER_WATCHER"
                        )
                        rows_saved = commit_res.get("saved_records", len(preview["valid_rows"]))
                        imported_count += 1

                        # Başarılı ise arşivle
                        shutil.move(str(file_path), str(archive_dir / dest_archive_name))
                        results.append({
                            "filename": file_path.name,
                            "module": "Üretim Fabrikası",
                            "status": "BAŞARILI",
                            "records": rows_saved,
                            "target_date": preview.get("date_range", "Bilinmiyor")
                        })

                except Exception as file_err:
                    logger.error(f"Dosya içe aktarma hatası ({file_path.name}): {file_err}", exc_info=True)
                    # Hatalı klasörüne taşı
                    shutil.move(str(file_path), str(error_dir / dest_archive_name))
                    results.append({
                        "filename": file_path.name,
                        "module": target_module,
                        "status": "HATA",
                        "error": str(file_err)
                    })

            # Son çalıştırma zamanını kaydet
            cfg["last_run_at"] = datetime.now().isoformat()
            FolderWatcherService.save_config(cfg)

            return {
                "success": True,
                "message": f"Tarama tamamlandı. {imported_count} dosya başarıyla içe aktarıldı ve arşivlendi.",
                "imported_count": imported_count,
                "files_processed": results
            }

        finally:
            db.close()
