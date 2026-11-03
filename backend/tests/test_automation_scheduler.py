import pytest
from datetime import date
from sqlalchemy.orm import Session

from backend.app.models.base import SessionLocal
from backend.app.core.scheduler import AutomationScheduler, AutomationConfig


@pytest.mark.asyncio
async def test_scheduler_lifecycle_and_execution():
    sched = AutomationScheduler()
    sched.config.enabled = True
    sched.config.run_time = "06:45"
    sched.config.auto_erp_sync = True
    sched.config.erp_type = "DEMO_SIMULATOR"
    sched.config.auto_email = False

    # Durum kontrolü
    status = sched.get_status()
    assert status["run_time"] == "06:45"
    assert status["auto_erp_sync"] is True

    # Başlat ve durdur
    sched.start()
    assert sched.is_running is True
    
    # 2026-10-02 için sabah brifingini çalıştır (Demo ERP verisi yükleyecek ve raporu oluşturacak)
    test_date = date(2026, 10, 2)
    res = await sched.execute_morning_briefing(target_date=test_date, force=True)
    assert res["success"] is True
    assert res["status"] == "COMPLETED"
    assert "report_id" in res
    assert res["date"] == "2026-10-02"

    # Zamanlayıcıyı durdur
    sched.stop()
    assert sched.is_running is False
