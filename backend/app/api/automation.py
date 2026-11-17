"""
Sabah Brifingi AI — Otomasyon ve Zamanlayıcı API Uç Noktaları
"""
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel
from typing import Optional, Dict, Any
from datetime import date
from sqlalchemy.orm import Session

from backend.app.models.base import get_db
from backend.app.core.scheduler import automation_scheduler, AutomationConfig
from backend.app.core.auth import require_roles

router = APIRouter(prefix="/automation", tags=["Automation Scheduler"], dependencies=[Depends(require_roles(["ADMIN"]))])


class AutomationConfigDto(BaseModel):
    enabled: bool = True
    run_time: str = "07:00"
    auto_erp_sync: bool = False
    erp_type: str = "DEMO_SIMULATOR"
    erp_connection_string: Optional[str] = ""
    auto_email: bool = False


class TriggerNowDto(BaseModel):
    target_date: Optional[str] = None  # YYYY-MM-DD
    force: bool = True


@router.get("/status")
def get_automation_status():
    """Zamanlayıcının çalışma durumunu, sonraki çalışma saatini ve son çalışma loglarını döner."""
    return automation_scheduler.get_status()


@router.post("/config")
def update_automation_config(dto: AutomationConfigDto, db: Session = Depends(get_db)):
    """Otomasyon zamanlayıcı yapılandırmasını günceller ve görevi yeniden zamanlar."""
    automation_scheduler.config.enabled = dto.enabled
    automation_scheduler.config.run_time = dto.run_time
    automation_scheduler.config.auto_erp_sync = dto.auto_erp_sync
    automation_scheduler.config.erp_type = dto.erp_type
    automation_scheduler.config.erp_connection_string = dto.erp_connection_string or ""
    automation_scheduler.config.auto_email = dto.auto_email

    automation_scheduler.save_config_to_db(db)
    automation_scheduler.reschedule_job()
    return automation_scheduler.get_status()


@router.post("/trigger-now")
async def trigger_automation_now(dto: TriggerNowDto):
    """
    Sabah brifingi üretim döngüsünü (ERP sync -> Rapor Üretimi -> PDF & E-posta)
    hemen manuel olarak tetikler.
    """
    t_date = None
    if dto.target_date:
        try:
            t_date = date.fromisoformat(dto.target_date)
        except ValueError:
            raise HTTPException(status_code=400, detail="Geçersiz tarih formatı (YYYY-MM-DD bekleniyor).")

    result = await automation_scheduler.execute_morning_briefing(target_date=t_date, force=dto.force)
    return result
