import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from backend.app.core.config import settings
from backend.app.models.base import Base, engine, SessionLocal
from backend.app.models.production import Tenant
from backend.app.adapters.excel_adapter import ExcelAdapter
from backend.app.api.upload import confirm_and_import_data
from backend.app.api.reports import generate_report_endpoint
import json

def seed_sample_data():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    
    tenant = db.query(Tenant).first()
    if not tenant:
        tenant = Tenant(name="Akdeniz Plastik & Metal Sanayi A.Ş.")
        db.add(tenant)
        db.commit()
        db.refresh(tenant)

    sample_dir = settings.SAMPLE_DIR
    
    # 1. Üretim Excel Dosyası
    excel_file = sample_dir / "ornek_uretim_verisi.xlsx"
    if excel_file.exists():
        adapter = ExcelAdapter(str(excel_file))
        insp = adapter.inspect()
        extracted = adapter.extract_and_normalize(insp["suggested_mappings"], "PRODUCTION")
        
        from backend.app.models.production import UploadBatch, ProductionRecord
        batch = UploadBatch(
            tenant_id=tenant.id,
            file_name=excel_file.name,
            file_hash=adapter.file_hash,
            dataset_type="PRODUCTION",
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
            db.add(ProductionRecord(
                batch_id=batch.id,
                tenant_id=tenant.id,
                record_date=r.get("record_date"),
                shift=r.get("shift"),
                work_center=r.get("work_center"),
                machine_code=r.get("machine_code"),
                product_code=r.get("product_code"),
                product_name=r.get("product_name"),
                planned_qty=r.get("planned_qty"),
                actual_qty=r.get("actual_qty"),
                good_qty=r.get("good_qty"),
                scrap_qty=r.get("scrap_qty"),
                planned_runtime_min=r.get("planned_runtime_min"),
                actual_runtime_min=r.get("actual_runtime_min")
            ))
        db.commit()
        print(f"Excel Üretim verisi yüklendi: {extracted['valid_rows']} satır.")

    # 2. Duruş CSV Dosyası
    downtime_file = sample_dir / "ornek_durus_verisi.csv"
    if downtime_file.exists():
        d_adapter = ExcelAdapter(str(downtime_file))
        d_insp = d_adapter.inspect()
        d_extracted = d_adapter.extract_and_normalize(d_insp["suggested_mappings"], "DOWNTIME")
        
        from backend.app.models.production import UploadBatch, DowntimeRecord
        d_batch = UploadBatch(
            tenant_id=tenant.id,
            file_name=downtime_file.name,
            file_hash=d_adapter.file_hash,
            dataset_type="DOWNTIME",
            data_period_start=d_extracted["period_start"],
            data_period_end=d_extracted["period_end"],
            total_rows=d_extracted["total_rows"],
            valid_rows=d_extracted["valid_rows"],
            error_rows=d_extracted["error_rows"],
            status="PROCESSED"
        )
        db.add(d_batch)
        db.commit()
        db.refresh(d_batch)
        
        for r in d_extracted["records"]:
            db.add(DowntimeRecord(
                batch_id=d_batch.id,
                tenant_id=tenant.id,
                record_date=r.get("record_date") or d_extracted["period_start"],
                shift=r.get("shift"),
                machine_code=r.get("machine_code"),
                category=r.get("category", "UNPLANNED"),
                reason=r.get("reason"),
                duration_min=r.get("duration_min", 0.0)
            ))
        db.commit()
        print(f"CSV Duruş verisi yüklendi: {d_extracted['valid_rows']} satır.")

    # 3. Sipariş CSV Dosyası
    order_file = sample_dir / "ornek_siparis_verisi.csv"
    if order_file.exists():
        o_adapter = ExcelAdapter(str(order_file))
        o_insp = o_adapter.inspect()
        o_extracted = o_adapter.extract_and_normalize(o_insp["suggested_mappings"], "ORDER")
        
        from backend.app.models.production import UploadBatch, OrderRecord
        o_batch = UploadBatch(
            tenant_id=tenant.id,
            file_name=order_file.name,
            file_hash=o_adapter.file_hash,
            dataset_type="ORDER",
            data_period_start=o_extracted["period_start"],
            data_period_end=o_extracted["period_end"],
            total_rows=o_extracted["total_rows"],
            valid_rows=o_extracted["valid_rows"],
            error_rows=o_extracted["error_rows"],
            status="PROCESSED"
        )
        db.add(o_batch)
        db.commit()
        db.refresh(o_batch)
        
        for r in o_extracted["records"]:
            db.add(OrderRecord(
                batch_id=o_batch.id,
                tenant_id=tenant.id,
                order_no=r.get("order_no"),
                customer_name=r.get("customer_name"),
                product_code=r.get("product_code") or "TANIMSIZ",
                order_qty=r.get("order_qty") or 0.0,
                delivered_qty=r.get("delivered_qty") or 0.0,
                planned_delivery_date=r.get("planned_delivery_date") or o_extracted["period_start"],
                status="DELIVERED" if (r.get("delivered_qty") or 0) >= (r.get("order_qty") or 0) else "PENDING"
            ))
        db.commit()
        print(f"CSV Sipariş verisi yüklendi: {o_extracted['valid_rows']} satır.")

    # 4. Raporu Önceden Üret
    rep = generate_report_endpoint(target_date=str(extracted["period_start"]), use_ai=False, db=db)
    print("Baslangic Raporu Basariyla Olusturuldu ve SQLite Veritabanina Kaydedildi.")
    
    db.close()

if __name__ == "__main__":
    seed_sample_data()
