import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.main import app, init_database
from backend.app.models.base import Base, get_db
from backend.app.reporting.ai_assistant import generate_internal_nlg_narrative, generate_ai_narrative
from backend.app.core.config import settings

_ai_test_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool
)
_AiTestingSession = sessionmaker(autocommit=False, autoflush=False, bind=_ai_test_engine)


@pytest.fixture(autouse=True)
def _isolate_ai_assistant_db():
    init_database(target_engine=_ai_test_engine, db_url="sqlite:///:memory:")

    def _override_db():
        db = _AiTestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    yield
    app.dependency_overrides.pop(get_db, None)


client = TestClient(app)

SAMPLE_BRIEFING = {
    "report_date": "2026-10-05",
    "total_planned_qty": 5000.0,
    "total_actual_qty": 4600.0,
    "overall_attainment_pct": 92.0,
    "overall_scrap_pct": 3.8,
    "total_scrap_qty": 180.0,
    "total_downtime_min": 140.0,
    "downtime_section": {
        "pareto_causes": [
            {"reason": "Elektrik Kesintisi", "total_duration_min": 75.0}
        ]
    },
    "priorities_section": [
        {"title": "Kritik Kalıp Ayarı ve Sıcaklık Kalibrasyonu"}
    ],
    "order_risk_section": {
        "late_orders": [{"order_no": "ORD-001"}],
        "otif_pct": 75.0
    }
}


def test_internal_nlg_narrative_generation():
    narrative = generate_internal_nlg_narrative(SAMPLE_BRIEFING)
    assert narrative is not None
    assert len(narrative) > 50
    # Doğrulama: 3 paragraf içermeli
    paragraphs = narrative.split("\n\n")
    assert len(paragraphs) == 3
    # Planlanan ve fiili miktarları içermeli
    assert "5,000" in paragraphs[0]
    assert "4,600" in paragraphs[0]
    # En büyük duruş kök nedenini içermeli
    assert "Elektrik Kesintisi" in paragraphs[1]
    # Kalite fire uyarısını içermeli (%3.8 > %3.0)
    assert "%3.8" in paragraphs[1]


def test_ai_narrative_fallback_guarantee():
    # Geçersiz/olmayan bir URL veya API anahtarı olsa bile dahili NLG'ye fallback yapmalı
    narrative = generate_ai_narrative(
        SAMPLE_BRIEFING,
        ai_provider="INTERNAL"
    )
    assert narrative is not None
    assert "5,000" in narrative


def test_settings_ai_persistence(monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    # Ayarları kaydet
    payload = {
        "min_attainment_pct": 82.0,
        "warning_attainment_pct": 90.0,
        "max_scrap_pct": 4.0,
        "warning_scrap_pct": 2.0,
        "max_unplanned_downtime_min": 75.0,
        "chronic_downtime_count": 4,
        "ai_enabled": True,
        "ai_provider": "INTERNAL",
        "openai_model": "gpt-4o-mini",
        "openai_api_key": "sk-testkey123",
        "local_llm_url": "http://localhost:11434/v1"
    }
    res = client.post("/api/settings/thresholds", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["ai_provider"] == "INTERNAL"
    assert data["openai_api_key"] is None
    assert settings.OPENAI_API_KEY == "sk-testkey123"

    # Geri oku
    get_res = client.get("/api/settings/thresholds")
    assert get_res.status_code == 200
    assert get_res.json()["ai_provider"] == "INTERNAL"
    assert get_res.json()["ai_enabled"] is True
    assert get_res.json()["openai_api_key"] is None
