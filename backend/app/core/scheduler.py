"""
Sabah Brifingi AI — Otomasyon ve Zamanlanmış Görev Motoru (APScheduler)
Her sabah belirlenen saatte (varsayılan 07:00) dünün üretim verilerini ERP'den çeker,
Sabah Brifingi raporunu üretir ve yöneticilere PDF olarak e-postalar.
"""
import logging
from datetime import datetime, date, timedelta
from typing import Dict, Any, Optional
from pydantic import BaseModel
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy.orm import Session

from backend.app.models.base import SessionLocal
from backend.app.models.settings import SystemSetting
from backend.app.analytics.calendar_manager import calendar_manager
from backend.app.reporting.briefing_generator import generate_and_save_report_from_db
from backend.app.reporting.pdf_exporter import generate_briefing_pdf_bytes
from backend.app.reporting.email_dispatcher import email_dispatcher, SmtpSettings
from backend.app.adapters.erp.implementations import (
    LogoErpAdapter,
    MikroErpAdapter,
    NetsisErpAdapter,
    GenericSqlAdapter,
    DemoErpSimulator,
)
from backend.app.models.production import (
    Tenant,
    UploadBatch,
    ProductionRecord,
    DowntimeRecord,
    OrderRecord,
)

logger = logging.getLogger("sabah_brifingi.scheduler")


class AutomationConfig(BaseModel):
    enabled: bool = True
    run_time: str = "07:00"  # HH:MM
    auto_erp_sync: bool = False
    erp_type: str = "DEMO_SIMULATOR"  # DEMO_SIMULATOR | LOGO | MIKRO | NETSIS | GENERIC_SQL
    erp_connection_string: str = ""
    auto_email: bool = False
    last_run_at: Optional[str] = None
    last_run_status: Optional[str] = "BEKLEMEDE"
    last_run_log: Optional[str] = None


class AutomationScheduler:
    """
    Arka plan zamanlayıcı ve iş orkestratörü.
    """
    def __init__(self):
        self.scheduler = AsyncIOScheduler()
        self.config = AutomationConfig()
        self.job_id = "morning_briefing_job"
        self.is_running = False

    def load_config_from_db(self, db: Session):
        """Veritabanından otomasyon yapılandırmasını yükler."""
        setting = db.query(SystemSetting).filter(SystemSetting.key == "automation_config").first()
        if setting and setting.value_json:
            try:
                self.config = AutomationConfig(**setting.value_json)
            except Exception as e:
                logger.error(f"Otomasyon ayarları okunamadı: {e}")

    def save_config_to_db(self, db: Session):
        """Otomasyon yapılandırmasını veritabanına yazar."""
        setting = db.query(SystemSetting).filter(SystemSetting.key == "automation_config").first()
        if not setting:
            setting = SystemSetting(key="automation_config", description="Sabah Brifingi Otomasyon Ayarları")
            db.add(setting)
        setting.value_json = self.config.model_dump()
        setting.updated_at = datetime.utcnow()
        db.commit()

    def start(self):
        """Zamanlayıcıyı başlatır ve sabah işini takvime ekler."""
        if not self.is_running:
            self.scheduler.start()
            self.is_running = True
            self.reschedule_job()
            logger.info("Sabah Brifingi otomasyon zamanlayıcısı başlatıldı.")

    def stop(self):
        """Zamanlayıcıyı durdurur."""
        if self.is_running:
            self.scheduler.shutdown(wait=False)
            self.is_running = False
            logger.info("Sabah Brifingi otomasyon zamanlayıcısı durduruldu.")

    def reschedule_job(self):
        """Yapılandırmadaki saat değerine göre cron tetikleyicisini günceller."""
        if self.scheduler.get_job(self.job_id):
            self.scheduler.remove_job(self.job_id)

        if not self.config.enabled:
            logger.info("Sabah Brifingi otomasyonu devre dışı bırakıldı.")
            return

        try:
            hour_str, min_str = self.config.run_time.split(":")
            hour = int(hour_str)
            minute = int(min_str)
        except Exception:
            hour, minute = 7, 0

        self.scheduler.add_job(
            self.execute_morning_briefing,
            trigger=CronTrigger(hour=hour, minute=minute),
            id=self.job_id,
            name="Sabah Brifingi Otomatik Raporlama ve Dağıtım",
            replace_existing=True,
        )
        logger.info(f"Sabah Brifingi görevi her gün {hour:02d}:{minute:02d} için zamanlandı.")

    def get_status(self) -> Dict[str, Any]:
        """Zamanlayıcının güncel durumunu döner."""
        job = self.scheduler.get_job(self.job_id) if self.is_running else None
        next_run = job.next_run_time.isoformat() if (job and job.next_run_time) else None
        
        return {
            "is_running": self.is_running,
            "job_enabled": self.config.enabled,
            "run_time": self.config.run_time,
            "next_run_time": next_run,
            "auto_erp_sync": self.config.auto_erp_sync,
            "erp_type": self.config.erp_type,
            "auto_email": self.config.auto_email,
            "last_run_at": self.config.last_run_at,
            "last_run_status": self.config.last_run_status,
            "last_run_log": self.config.last_run_log,
        }

    async def execute_morning_briefing(self, target_date: Optional[date] = None, force: bool = False) -> Dict[str, Any]:
        """
        Sabah brifingi zincirini icra eder:
        1. Çalışma takvimine göre hedef raporlama gününü tespit et.
        2. Gerekirse ERP'den canlı veriyi çek ve yerel SQLite'a kaydet.
        3. Brifing raporunu (KPI, Pareto, Kural Uyarıları, Aksiyonlar) üret.
        4. Gerekirse PDF üretip yöneticilere e-postala.
        """
        now = datetime.now()
        run_timestamp = now.strftime("%Y-%m-%d %H:%M:%S")
        self.config.last_run_at = run_timestamp

        # 1. Hedef günü belirle
        today = now.date()
        if target_date is None:
            # Bugün çalışma günü mü?
            if not force and not calendar_manager.is_working_day(today):
                log_msg = f"{today.strftime('%d.%m.%Y')} fabrika çalışma takviminde tatil olarak işaretli. Görev atlandı."
                self.config.last_run_status = "ATLANDI (TATİL)"
                self.config.last_run_log = log_msg
                return {"success": True, "status": "SKIPPED", "message": log_msg}

            # Brifingin hedef günü: bir önceki çalışma günü (dün veya cuma/cumartesi)
            eval_date = calendar_manager.get_previous_working_day(today)
        else:
            eval_date = target_date

        logs = [f"[{run_timestamp}] Sabah Brifingi otomasyonu başlatıldı. Hedef Değerlendirme Günü: {eval_date.strftime('%d.%m.%Y')}"]

        db = SessionLocal()
        try:
            # 2. ERP Senkronizasyonu (Aktifse)
            if self.config.auto_erp_sync:
                logs.append(f"ERP senkronizasyonu başlatılıyor ({self.config.erp_type})...")
                sync_res = self.sync_erp_data_for_date(db, eval_date)
                logs.append(f"ERP Sonucu: {sync_res.get('message')}")

            # 3. Brifing Raporunu Üret
            logs.append("Deterministik analiz ve brifing raporu üretiliyor...")
            briefing = generate_and_save_report_from_db(db, eval_date)
            logs.append(f"Rapor başarıyla oluşturuldu (ID: {briefing.get('id')}).")

            # 4. E-Posta Dağıtımı (Aktifse)
            if self.config.auto_email:
                logs.append("PDF raporu oluşturuluyor ve e-posta dağıtımı başlatılıyor...")
                # SMTP ayarlarını db'den al
                smtp_setting = db.query(SystemSetting).filter(SystemSetting.key == "smtp_config").first()
                smtp_cfg = SmtpSettings(**smtp_setting.value_json) if (smtp_setting and smtp_setting.value_json) else SmtpSettings()
                
                pdf_bytes = generate_briefing_pdf_bytes(briefing)
                kpi_map = {
                    "attainment_pct": briefing.get("overall_attainment_pct"),
                    "scrap_pct": briefing.get("overall_scrap_pct"),
                    "downtime_minutes": briefing.get("total_downtime_min"),
                    "otif_pct": briefing.get("order_risk_section", {}).get("otif_pct"),
                }
                email_res = email_dispatcher.send_briefing_email(
                    report_date=eval_date,
                    kpis=kpi_map,
                    pdf_bytes=pdf_bytes,
                    alerts_count=briefing.get("critical_alerts_count", 0) + briefing.get("warning_alerts_count", 0),
                    actions_count=briefing.get("open_actions_count", 0),
                    config=smtp_cfg,
                )
                logs.append(f"E-Posta Dağıtım Sonucu: {email_res.get('message')}")

            self.config.last_run_status = "BAŞARILI"
            self.config.last_run_log = "\n".join(logs)
            self.save_config_to_db(db)

            return {
                "success": True,
                "status": "COMPLETED",
                "report_id": briefing.get("id"),
                "date": eval_date.strftime("%Y-%m-%d"),
                "logs": logs
            }

        except Exception as e:
            error_msg = f"Otomasyon çalıştırma hatası: {str(e)}"
            logger.error(error_msg, exc_info=True)
            logs.append(f"HATA: {error_msg}")
            self.config.last_run_status = "HATA"
            self.config.last_run_log = "\n".join(logs)
            self.save_config_to_db(db)
            return {"success": False, "status": "ERROR", "message": error_msg, "logs": logs}
        finally:
            db.close()

    def sync_erp_data_for_date(self, db: Session, target_date: date) -> Dict[str, Any]:
        """Seçili ERP adaptöründen verileri çeker ve veritabanına yazar."""
        erp_type = self.config.erp_type
        conn_str = self.config.erp_connection_string

        adapter = None
        if erp_type == "DEMO_SIMULATOR":
            adapter = DemoErpSimulator()
            adapter.seed_data_for_date(target_date)
        elif erp_type == "LOGO":
            adapter = LogoErpAdapter(connection_string=conn_str)
        elif erp_type == "MIKRO":
            adapter = MikroErpAdapter(connection_string=conn_str)
        elif erp_type == "NETSIS":
            adapter = NetsisErpAdapter(connection_string=conn_str)
        elif erp_type == "GENERIC_SQL":
            adapter = GenericSqlAdapter(connection_string=conn_str)
        else:
            return {"success": False, "message": f"Bilinmeyen ERP türü: {erp_type}"}

        extracted = adapter.extract_all(target_date)

        tenant = db.query(Tenant).first()
        if not tenant:
            tenant = Tenant(name="Varsayılan Fabrika")
            db.add(tenant)
            db.commit()
            db.refresh(tenant)

        # Batch kaydı oluştur
        batch = UploadBatch(
            tenant_id=tenant.id,
            file_name=f"ERP_SYNC_{erp_type}_{target_date.strftime('%Y%m%d')}",
            file_hash=f"ERP_{erp_type}_{target_date.strftime('%Y%m%d')}_{datetime.utcnow().timestamp()}",
            dataset_type="ERP_SYNC",
            total_rows=extracted["production_count"] + extracted["downtime_count"] + extracted["order_count"],
            valid_rows=extracted["production_count"] + extracted["downtime_count"] + extracted["order_count"],
            error_rows=0,
            status="PROCESSED"
        )
        db.add(batch)
        db.flush()

        # Eski verileri temizle
        db.query(ProductionRecord).filter(ProductionRecord.record_date == target_date).delete()
        db.query(DowntimeRecord).filter(DowntimeRecord.record_date == target_date).delete()

        # Üretim kayıtlarını ekle
        for r in extracted["production_records"]:
            db.add(ProductionRecord(
                batch_id=batch.id,
                tenant_id=tenant.id,
                record_date=target_date,
                shift=r.get("shift"),
                machine_code=r.get("machine_code"),
                product_code=r.get("product_code"),
                product_name=r.get("product_name"),
                planned_qty=r.get("planned_qty"),
                actual_qty=r.get("actual_qty"),
                scrap_qty=r.get("scrap_qty") or 0.0,
                good_qty=(r.get("actual_qty") or 0.0) - (r.get("scrap_qty") or 0.0)
            ))

        # Duruş kayıtlarını ekle
        for r in extracted["downtime_records"]:
            db.add(DowntimeRecord(
                batch_id=batch.id,
                tenant_id=tenant.id,
                record_date=target_date,
                shift=r.get("shift"),
                machine_code=r.get("machine_code"),
                reason=r.get("reason"),
                category=r.get("category") or "UNPLANNED",
                duration_min=r.get("duration_minutes") or 0.0,
                root_cause_notes=r.get("notes")
            ))

        # Sipariş kayıtlarını ekle
        for r in extracted["order_records"]:
            p_date = target_date
            if r.get("promised_date"):
                try:
                    p_date = date.fromisoformat(str(r.get("promised_date")))
                except Exception:
                    p_date = target_date

            db.add(OrderRecord(
                batch_id=batch.id,
                tenant_id=tenant.id,
                order_no=r.get("order_number") or "SIP-ERP",
                customer_name=r.get("customer_name"),
                product_code=r.get("product_code") or "PRD-ERP",
                order_qty=r.get("order_qty") or 0.0,
                planned_delivery_date=p_date,
                delivered_qty=r.get("delivered_qty") or 0.0,
                status=r.get("status") or "PENDING"
            ))

        db.commit()
        return {
            "success": True,
            "message": f"{extracted['production_count']} üretim, {extracted['downtime_count']} duruş ve {extracted['order_count']} sipariş ERP'den aktarıldı."
        }


# Varsayılan global otomasyon zamanlayıcı örneği
automation_scheduler = AutomationScheduler()
