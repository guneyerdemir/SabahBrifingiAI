"""
Sabah Brifingi AI — Ortak Ağ Klasörü İzleyicisi (Faz 2 Kurumsal Otomasyon Modülü)
Şeflerin veya departman yetkililerinin ortak ağ sürücüsüne (UNC / Paylaşım Klasörü)
bıraktığı Excel ve CSV dosyalarını yönetici müdahalesi olmadan otomatik algılar ve içe aktarır.

Not: İlk sürümde Faz 2 lisansı olmadan kilitlidir. Arayüzde müşteriye varlığı gösterilir.
"""

import os
import shutil
from pathlib import Path
from datetime import datetime, date
from typing import Dict, Any, List, Optional

from backend.app.core.config import STORAGE_DIR, BASE_DIR
from backend.app.core.licensing import check_current_license
from backend.app.adapters.excel_adapter import ExcelAdapter
from backend.app.models.base import SessionLocal
from backend.app.models.production import Tenant, UploadBatch, ProductionRecord, DowntimeRecord, OrderRecord

class NetworkWatcherService:
    def __init__(self, watch_folder: Optional[str] = None):
        self.watch_folder = Path(watch_folder) if watch_folder else (BASE_DIR / "data" / "incoming_network")
        self.archive_folder = self.watch_folder / "Arsiv"

    def is_unlocked(self) -> bool:
        """Faz 2 yetkisi lisans dosyasında açık mı kontrol eder."""
        lic = check_current_license()
        return lic.get("phase2_unlocked", False)

    def get_status_info(self) -> Dict[str, Any]:
        """Arayüz için modül durumu ve açıklamasını döner."""
        unlocked = self.is_unlocked()
        return {
            "unlocked": unlocked,
            "status_title": "Kurumsal Otomasyon Aktif" if unlocked else "Faz 2 Kurumsal Özelliği (Kilitli)",
            "description": (
                "Ortak ağ klasöründeki üretim, duruş ve sipariş dosyaları her sabah "
                "yönetici müdahalesi olmadan arka planda otomatik işlenir."
                if unlocked else
                "Bu özellik Faz 2 kurumsal aşamada devreye alınacaktır. Yetkililerin ağ klasörüne "
                "bıraktığı dosyaların sisteme otomatik akmasını sağlar. Yöneticinin manuel dosya "
                "yüklemesine gerek kalmaz."
            ),
            "watch_folder": str(self.watch_folder)
        }

    def scan_and_ingest(self) -> Dict[str, Any]:
        """Ağ klasörünü tarar ve yeni düşen dosyaları otomatik veritabanına aktarır."""
        if not self.is_unlocked():
            return {
                "success": False,
                "error": "LOCKED",
                "message": "Ortak Ağ Klasörü İzleyicisi Faz 2 kurumsal lisansı gerektirmektedir."
            }

        if not self.watch_folder.exists():
            return {
                "success": False,
                "error": "NOT_FOUND",
                "message": f"Ağ klasörü bulunamadı: {self.watch_folder}"
            }

        self.archive_folder.mkdir(parents=True, exist_ok=True)

        supported_exts = [".xlsx", ".xls", ".csv"]
        processed_files = []
        errors = []

        # Geçici office dosyalarını ( ~$ ile başlayan ) atla
        files = [
            f for f in self.watch_folder.iterdir()
            if f.is_file() and f.suffix.lower() in supported_exts and not f.name.startswith("~$")
        ]

        if not files:
            return {"success": True, "processed_count": 0, "message": "Klasörde yeni dosya yok."}

        db = SessionLocal()
        try:
            tenant = db.query(Tenant).first()
            if not tenant:
                tenant = Tenant(name="Akdeniz Plastik & Metal Sanayi A.Ş.")
                db.add(tenant)
                db.commit()
                db.refresh(tenant)

            for file_path in files:
                try:
                    adapter = ExcelAdapter(file_path)
                    
                    # Mükerrer dosya kontrolü (SHA256)
                    existing = db.query(UploadBatch).filter(UploadBatch.file_hash == adapter.file_hash).first()
                    if existing:
                        # Zaten işlenmiş, arşive taşı
                        target = self.archive_folder / f"TEKRAR_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{file_path.name}"
                        shutil.move(str(file_path), str(target))
                        continue

                    insp = adapter.inspect()
                    d_type = insp["detected_type"]
                    extracted = adapter.extract_records(d_type)

                    batch = UploadBatch(
                        tenant_id=tenant.id,
                        file_name=file_path.name,
                        file_hash=adapter.file_hash,
                        dataset_type=d_type,
                        data_period_start=extracted["period_start"],
                        data_period_end=extracted["period_end"],
                        total_rows=extracted["total_rows"],
                        valid_rows=extracted["valid_rows"],
                        error_rows=extracted["error_rows"],
                        status="PROCESSED"
                    )
                    db.add(batch)
                    db.commit()
                    db.refresh(batch)

                    for r in extracted["records"]:
                        r_date = r.get("record_date") or extracted["period_start"] or date.today()
                        if d_type in ["PRODUCTION", "COMBINED"]:
                            db.add(ProductionRecord(
                                batch_id=batch.id,
                                tenant_id=tenant.id,
                                record_date=r_date,
                                shift=r.get("shift"),
                                work_center=r.get("work_center"),
                                machine_code=r.get("machine_code", "GENEL"),
                                product_code=r.get("product_code"),
                                product_name=r.get("product_name"),
                                planned_qty=r.get("planned_qty"),
                                actual_qty=r.get("actual_qty"),
                                good_qty=r.get("good_qty"),
                                scrap_qty=r.get("scrap_qty"),
                                planned_runtime_min=r.get("planned_runtime_min"),
                                actual_runtime_min=r.get("actual_runtime_min")
                            ))
                        elif d_type == "DOWNTIME":
                            db.add(DowntimeRecord(
                                batch_id=batch.id,
                                tenant_id=tenant.id,
                                record_date=r_date,
                                shift=r.get("shift"),
                                work_center=r.get("work_center"),
                                machine_code=r.get("machine_code", "GENEL"),
                                category=r.get("category", "PLANSIZ"),
                                reason=r.get("reason", "Genel Duruş"),
                                duration_min=r.get("duration_min", 0.0)
                            ))
                        elif d_type == "ORDER":
                            db.add(OrderRecord(
                                batch_id=batch.id,
                                tenant_id=tenant.id,
                                order_no=r.get("order_no", "SIP-00"),
                                customer_name=r.get("customer_name", "Müşteri"),
                                product_code=r.get("product_code"),
                                order_qty=r.get("order_qty", 0.0),
                                delivered_qty=r.get("delivered_qty", 0.0),
                                planned_delivery_date=r.get("planned_delivery_date"),
                                actual_delivery_date=r.get("actual_delivery_date")
                            ))
                    db.commit()

                    # İşlenen dosyayı arşive taşı
                    target = self.archive_folder / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{file_path.name}"
                    shutil.move(str(file_path), str(target))
                    processed_files.append(file_path.name)
                except Exception as e:
                    errors.append(f"{file_path.name}: {str(e)}")

            return {
                "success": True,
                "processed_count": len(processed_files),
                "processed_files": processed_files,
                "errors": errors
            }
        finally:
            db.close()
