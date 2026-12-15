import pytest
import io
import json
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
def setup_auth_and_db_override():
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

def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

def test_get_threshold_settings():
    response = client.get("/api/settings/thresholds")
    assert response.status_code == 200
    data = response.json()
    assert "min_attainment_pct" in data
    assert "max_scrap_pct" in data

def test_upload_inspect_and_confirm_flow():
    # 1. Örnek CSV verisini oluştur
    csv_content = (
        "Tarih;Makine;Planlanan Adet;Gerçekleşen Adet;Fire Adedi\n"
        "2026-10-02;ENJ-01;2000;1900;40\n"
        "2026-10-02;ENJ-02;1500;1400;50\n"
    ).encode("utf-8")

    # 2. Dosyayı inspect et
    files = {"file": ("test_uretim.csv", io.BytesIO(csv_content), "text/csv")}
    inspect_resp = client.post("/api/upload/inspect", files=files)
    assert inspect_resp.status_code == 200
    inspect_data = inspect_resp.json()
    assert "suggested_mappings" in inspect_data
    temp_file = inspect_data["file_name"]

    # 3. İçe aktarmayı onayla
    confirm_data = {
        "temp_file_name": temp_file,
        "dataset_type": "PRODUCTION",
        "mappings_json": json.dumps(inspect_data["suggested_mappings"])
    }
    confirm_resp = client.post("/api/upload/confirm", data=confirm_data)
    assert confirm_resp.status_code == 200
    confirm_json = confirm_resp.json()
    assert confirm_json["valid_rows"] == 2
    assert confirm_json["error_rows"] == 0

def test_generate_and_get_report():
    # 2026-10-02 için brifing üret
    gen_resp = client.post("/api/reports/generate?target_date=2026-10-02")
    assert gen_resp.status_code == 200
    rep_data = gen_resp.json()
    assert rep_data["report_date"] == "2026-10-02"
    assert "executive_summary" in rep_data
    assert len(rep_data["kpis"]) > 0

    # Raporu ID ile PDF olarak talep et
    rep_id = rep_data["id"]
    pdf_resp = client.get(f"/api/reports/{rep_id}/pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert len(pdf_resp.content) > 1000

    # Rapor geçmişi listele
    hist_resp = client.get("/api/reports/history")
    assert hist_resp.status_code == 200
    assert len(hist_resp.json()) >= 1
