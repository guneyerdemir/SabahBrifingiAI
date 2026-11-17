"""
Sabah Brifingi AI — Çalışma Takvimi ve Vardiya API Uç Noktaları
"""
from fastapi import APIRouter, Depends, HTTPException
from typing import List
from datetime import date
from sqlalchemy.orm import Session

from backend.app.models.base import get_db
from backend.app.models.settings import SystemSetting
from backend.app.core.auth import require_roles
from backend.app.analytics.calendar_manager import (
    calendar_manager,
    CalendarSettings,
    ShiftDefinition,
)

router = APIRouter(prefix="/calendar", tags=["Calendar & Shifts"], dependencies=[Depends(require_roles(["ADMIN"]))])


@router.get("/config", response_model=CalendarSettings)
def get_calendar_config(db: Session = Depends(get_db)):
    """Mevcut fabrika çalışma günleri, tatiller ve vardiya yapılandırmasını döner."""
    setting = db.query(SystemSetting).filter(SystemSetting.key == "calendar_config").first()
    if setting and setting.value_json:
        return CalendarSettings(**setting.value_json)
    return calendar_manager.settings


@router.post("/config", response_model=CalendarSettings)
def update_calendar_config(dto: CalendarSettings, db: Session = Depends(get_db)):
    """Fabrika çalışma günleri, tatiller ve vardiya yapılandırmasını günceller."""
    setting = db.query(SystemSetting).filter(SystemSetting.key == "calendar_config").first()
    if not setting:
        setting = SystemSetting(key="calendar_config", description="Çalışma Takvimi ve Vardiya Ayarları")
        db.add(setting)

    setting.value_json = dto.model_dump()
    db.commit()

    calendar_manager.settings = dto
    return dto


@router.get("/check-date/{query_date}")
def check_date_status(query_date: str):
    """Verilen günün fabrika takvimine göre çalışma günü mü tatil mi olduğunu ve önceki iş gününü döner."""
    try:
        d = date.fromisoformat(query_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Geçersiz tarih formatı (YYYY-MM-DD bekleniyor).")

    is_work = calendar_manager.is_working_day(d)
    is_hol = calendar_manager.is_holiday(d)
    prev_work = calendar_manager.get_previous_working_day(d)

    return {
        "date": query_date,
        "is_working_day": is_work,
        "is_holiday": is_hol,
        "previous_working_day": prev_work.strftime("%Y-%m-%d"),
    }
