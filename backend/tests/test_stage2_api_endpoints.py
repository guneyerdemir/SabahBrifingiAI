import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.main import app, init_database
from backend.app.models.base import Base, get_db
from backend.app.core.auth import get_current_user, AuthenticatedUser

_test_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool
)
_TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=_test_engine)


@pytest.fixture(scope="module", autouse=True)
def setup_isolated_db():
    init_database(target_engine=_test_engine, db_url="sqlite:///:memory:")
    yield
    Base.metadata.drop_all(bind=_test_engine)


@pytest.fixture(autouse=True)
def setup_auth_and_db_override(monkeypatch):
    import backend.app.core.scheduler as scheduler_module
    monkeypatch.setattr(scheduler_module, "SessionLocal", _TestingSessionLocal)

    def _override_get_db():
        db = _TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id="USR-TEST-ADMIN",
        tenant_id="T-RET",
        username="admin",
        full_name="Admin",
        role="ADMIN"
    )
    yield
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_db, None)


client = TestClient(app)


def test_calendar_endpoints():
    # GET /api/calendar/config
    res = client.get("/api/calendar/config")
    assert res.status_code == 200
    data = res.json()
    assert "work_saturday" in data
    assert "shifts" in data

    # POST /api/calendar/config
    data["work_saturday"] = True
    data["work_sunday"] = False
    post_res = client.post("/api/calendar/config", json=data)
    assert post_res.status_code == 200
    assert post_res.json()["work_saturday"] is True

    # GET /api/calendar/check-date
    chk_res = client.get("/api/calendar/check-date/2026-10-05")
    assert chk_res.status_code == 200
    chk_data = chk_res.json()
    assert chk_data["date"] == "2026-10-05"
    assert "is_working_day" in chk_data
    assert "previous_working_day" in chk_data


def test_erp_endpoints():
    # POST /api/erp/test-connection (Demo Simulator)
    conn_res = client.post("/api/erp/test-connection", json={
        "erp_type": "DEMO_SIMULATOR"
    })
    assert conn_res.status_code == 200
    assert conn_res.json()["success"] is True

    # POST /api/erp/inspect
    inspect_res = client.post("/api/erp/inspect", json={
        "erp_type": "DEMO_SIMULATOR"
    })
    assert inspect_res.status_code == 200
    assert inspect_res.json()["all_views_ready"] is True

    # POST /api/erp/sync
    sync_res = client.post("/api/erp/sync", json={
        "target_date": "2026-10-02",
        "erp_type": "DEMO_SIMULATOR"
    })
    assert sync_res.status_code == 200
    assert sync_res.json()["success"] is True


def test_smtp_endpoints():
    # GET /api/smtp/config
    res = client.get("/api/smtp/config")
    assert res.status_code == 200
    assert "smtp_server" in res.json()

    # POST /api/smtp/config
    config_data = {
        "enabled": False,
        "smtp_server": "smtp.office365.com",
        "smtp_port": 587,
        "use_tls": True,
        "use_ssl": False,
        "username": "brifing@firma.com",
        "password": "secret_password",
        "sender_email": "brifing@firma.com",
        "sender_name": "Sabah Asistanı",
        "recipients": ["mudur@firma.com"]
    }
    post_res = client.post("/api/smtp/config", json=config_data)
    assert post_res.status_code == 200
    assert post_res.json()["smtp_server"] == "smtp.office365.com"


def test_automation_endpoints():
    # GET /api/automation/status
    res = client.get("/api/automation/status")
    assert res.status_code == 200
    data = res.json()
    assert "run_time" in data
    assert "is_running" in data

    # POST /api/automation/config
    conf_res = client.post("/api/automation/config", json={
        "enabled": True,
        "run_time": "07:15",
        "auto_erp_sync": True,
        "erp_type": "DEMO_SIMULATOR",
        "auto_email": False
    })
    assert conf_res.status_code == 200
    assert conf_res.json()["run_time"] == "07:15"

    # POST /api/automation/trigger-now
    trig_res = client.post("/api/automation/trigger-now", json={
        "target_date": "2026-10-02",
        "force": True
    })
    assert trig_res.status_code == 200
    assert trig_res.json()["success"] is True
