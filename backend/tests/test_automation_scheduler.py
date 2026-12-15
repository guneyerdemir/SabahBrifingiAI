import pytest
from datetime import date
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.main import init_database
from backend.app.models.base import Base
import backend.app.core.scheduler as scheduler_module
from backend.app.core.scheduler import AutomationScheduler, AutomationConfig


@pytest.mark.asyncio
async def test_scheduler_lifecycle_and_execution(monkeypatch):
    eng = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )
    init_database(target_engine=eng, db_url="sqlite:///:memory:")
    IsoSession = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    monkeypatch.setattr(scheduler_module, "SessionLocal", IsoSession)

    try:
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
    finally:
        Base.metadata.drop_all(bind=eng)
        eng.dispose()
