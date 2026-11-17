from typing import Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.models.base import get_db
from backend.app.models.settings import SystemSetting
from backend.app.core.auth import require_roles

router = APIRouter(prefix="/settings", tags=["Settings"], dependencies=[Depends(require_roles(["ADMIN"]))])


class ThresholdSettingsDto(BaseModel):
    min_attainment_pct: float = settings.THRESHOLD_MIN_ATTAINMENT_PCT
    warning_attainment_pct: float = settings.THRESHOLD_WARNING_ATTAINMENT_PCT
    max_scrap_pct: float = settings.THRESHOLD_MAX_SCRAP_PCT
    warning_scrap_pct: float = settings.THRESHOLD_WARNING_SCRAP_PCT
    max_unplanned_downtime_min: float = settings.THRESHOLD_MAX_UNPLANNED_DOWNTIME_MIN
    chronic_downtime_count: int = settings.THRESHOLD_CHRONIC_DOWNTIME_COUNT
    ai_enabled: bool = settings.AI_ENABLED
    ai_provider: str = settings.AI_PROVIDER
    openai_model: str = settings.OPENAI_MODEL
    openai_api_key: Optional[str] = None
    local_llm_url: Optional[str] = None


def apply_thresholds_to_runtime(data: dict):
    if "min_attainment_pct" in data and data["min_attainment_pct"] is not None:
        settings.THRESHOLD_MIN_ATTAINMENT_PCT = float(data["min_attainment_pct"])
    if "warning_attainment_pct" in data and data["warning_attainment_pct"] is not None:
        settings.THRESHOLD_WARNING_ATTAINMENT_PCT = float(data["warning_attainment_pct"])
    if "max_scrap_pct" in data and data["max_scrap_pct"] is not None:
        settings.THRESHOLD_MAX_SCRAP_PCT = float(data["max_scrap_pct"])
    if "warning_scrap_pct" in data and data["warning_scrap_pct"] is not None:
        settings.THRESHOLD_WARNING_SCRAP_PCT = float(data["warning_scrap_pct"])
    if "max_unplanned_downtime_min" in data and data["max_unplanned_downtime_min"] is not None:
        settings.THRESHOLD_MAX_UNPLANNED_DOWNTIME_MIN = float(data["max_unplanned_downtime_min"])
    if "chronic_downtime_count" in data and data["chronic_downtime_count"] is not None:
        settings.THRESHOLD_CHRONIC_DOWNTIME_COUNT = int(data["chronic_downtime_count"])
    if "ai_enabled" in data and data["ai_enabled"] is not None:
        settings.AI_ENABLED = bool(data["ai_enabled"])
    if "ai_provider" in data and data["ai_provider"]:
        settings.AI_PROVIDER = str(data["ai_provider"])
    if "openai_model" in data and data["openai_model"]:
        settings.OPENAI_MODEL = str(data["openai_model"])
    if "openai_api_key" in data:
        settings.OPENAI_API_KEY = data["openai_api_key"]
    if "local_llm_url" in data:
        settings.LOCAL_LLM_URL = data["local_llm_url"]


@router.get("/thresholds", response_model=ThresholdSettingsDto)
def get_thresholds(db: Session = Depends(get_db)):
    """Mevcut KPI tolerans eşiklerini ve sistem ayarlarını döner."""
    setting = db.query(SystemSetting).filter(SystemSetting.key == "thresholds_config").first()
    if setting and setting.value_json:
        apply_thresholds_to_runtime(setting.value_json)
        safe_data = dict(setting.value_json)
        safe_data["openai_api_key"] = None
        return ThresholdSettingsDto(**safe_data)

    return ThresholdSettingsDto(
        min_attainment_pct=settings.THRESHOLD_MIN_ATTAINMENT_PCT,
        warning_attainment_pct=settings.THRESHOLD_WARNING_ATTAINMENT_PCT,
        max_scrap_pct=settings.THRESHOLD_MAX_SCRAP_PCT,
        warning_scrap_pct=settings.THRESHOLD_WARNING_SCRAP_PCT,
        max_unplanned_downtime_min=settings.THRESHOLD_MAX_UNPLANNED_DOWNTIME_MIN,
        chronic_downtime_count=settings.THRESHOLD_CHRONIC_DOWNTIME_COUNT,
        ai_enabled=settings.AI_ENABLED,
        ai_provider=settings.AI_PROVIDER,
        openai_model=settings.OPENAI_MODEL,
        openai_api_key=None,
        local_llm_url=settings.LOCAL_LLM_URL
    )


@router.post("/thresholds", response_model=ThresholdSettingsDto)
def update_thresholds(new_settings: ThresholdSettingsDto, db: Session = Depends(get_db)):
    """KPI tolerans eşiklerini ve AI ayarlarını günceller ve veritabanına kaydeder."""
    setting = db.query(SystemSetting).filter(SystemSetting.key == "thresholds_config").first()
    if not setting:
        setting = SystemSetting(key="thresholds_config", description="KPI Tolerans ve AI Ayarları")
        db.add(setting)

    data = new_settings.model_dump()
    if not data.get("openai_api_key"):
        data["openai_api_key"] = (setting.value_json or {}).get("openai_api_key") if setting.value_json else None
    setting.value_json = data
    db.commit()

    apply_thresholds_to_runtime(data)
    result = dict(data)
    result["openai_api_key"] = None
    return ThresholdSettingsDto(**result)
