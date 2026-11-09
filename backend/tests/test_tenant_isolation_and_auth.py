"""
SabahBrifingiAI — Çok Kiracılı (Multi-Tenant) İzolasyon ve Kimlik Doğrulama Testleri
Kiracı sınırlarının sunucu tarafında korunmasını, yetkisiz çapraz erişim teşebbüslerinin
(cross-tenant attacks) 403 Forbidden ile kesin olarak engellenmesini test eder.
"""

import pytest
from datetime import date
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.models.base import Base, get_db
from backend.app.models.retail import RetailTenant, Branch, RetailUser
from backend.app.core.auth import hash_password, create_access_token
from backend.app.main import app

# İzole test veritabanı
engine_test = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine_test)


@pytest.fixture(scope="module")
def setup_multi_tenant_db():
    Base.metadata.create_all(bind=engine_test)
    db = TestingSessionLocal()

    # Kiracı 1: Ege Şarküteri
    tenant_1 = RetailTenant(code="EGE_RETAIL", name="Ege Şarküteri Ltd.")
    db.add(tenant_1)
    db.flush()

    branch_1 = Branch(tenant_id=tenant_1.id, code="EGE-01", name="İzmir Alsancak")
    db.add(branch_1)

    user_1 = RetailUser(
        tenant_id=tenant_1.id,
        branch_id=branch_1.id,
        username="ege_admin",
        full_name="Ege Yöneticisi",
        hashed_password=hash_password("Ege123!"),
        role="OWNER"
    )
    db.add(user_1)

    # Kiracı 2: Marmara Mandıra
    tenant_2 = RetailTenant(code="MARMARA_MANDIRA", name="Marmara Mandıra A.Ş.")
    db.add(tenant_2)
    db.flush()

    branch_2 = Branch(tenant_id=tenant_2.id, code="MAR-01", name="Bursa Nilüfer")
    db.add(branch_2)

    user_2 = RetailUser(
        tenant_id=tenant_2.id,
        branch_id=branch_2.id,
        username="marmara_admin",
        full_name="Marmara Yöneticisi",
        hashed_password=hash_password("Marmara123!"),
        role="OWNER"
    )
    db.add(user_2)

    db.commit()

    yield {
        "tenant_1": tenant_1,
        "branch_1": branch_1,
        "user_1": user_1,
        "tenant_2": tenant_2,
        "branch_2": branch_2,
        "user_2": user_2
    }

    db.close()
    Base.metadata.drop_all(bind=engine_test)


@pytest.fixture
def client(setup_multi_tenant_db):
    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    test_client = TestClient(app)
    yield test_client
    app.dependency_overrides.clear()


def test_login_successful(client, setup_multi_tenant_db):
    """Geçerli kullanıcı adı ve parola ile başarılı giriş ve token alımı."""
    res = client.post("/api/auth/login", json={
        "username": "ege_admin",
        "password": "Ege123!"
    })
    assert res.status_code == 200
    data = res.json()
    assert "access_token" in data
    assert data["username"] == "ege_admin"
    assert data["role"] == "OWNER"


def test_login_invalid_password_rejected(client):
    """Hatalı parola ile girişin 401 Unauthorized ile reddedilmesi."""
    res = client.post("/api/auth/login", json={
        "username": "ege_admin",
        "password": "WrongPassword99!"
    })
    assert res.status_code == 401
    assert "hatalı" in res.json()["detail"].lower()


def test_cross_tenant_access_rejected_with_403(client, setup_multi_tenant_db):
    """
    Kritik Negatif Test:
    Kiracı 1'in token'ı ile Kiracı 2'nin verisine (tenant_id query param ile)
    erişmeye çalışan bir saldırı kesinlikle 403 Forbidden ile durdurulmalıdır.
    """
    t1 = setup_multi_tenant_db["tenant_1"]
    u1 = setup_multi_tenant_db["user_1"]
    t2 = setup_multi_tenant_db["tenant_2"]

    token_1 = create_access_token(
        user_id=u1.id,
        tenant_id=t1.id,
        username=u1.username,
        role=u1.role
    )

    # Kiracı 1 oturumu ile Kiracı 2 verisini isteme teşebbüsü
    headers = {"Authorization": f"Bearer {token_1}"}
    res = client.get(f"/api/retail/branches?client_tenant_id={t2.id}", headers=headers)

    assert res.status_code == 403
    assert "Güvenlik İhlali" in res.json()["detail"]


def test_tenant_branch_isolation(client, setup_multi_tenant_db):
    """Kiracı 1 yalnızca kendi şubelerini (İzmir) görebilmeli, Kiracı 2'nin şubelerini (Bursa) görememelidir."""
    t1 = setup_multi_tenant_db["tenant_1"]
    u1 = setup_multi_tenant_db["user_1"]

    token_1 = create_access_token(
        user_id=u1.id,
        tenant_id=t1.id,
        username=u1.username,
        role=u1.role
    )

    headers = {"Authorization": f"Bearer {token_1}"}
    res = client.get("/api/retail/branches", headers=headers)

    assert res.status_code == 200
    branches = res.json()
    assert len(branches) == 1
    assert branches[0]["code"] == "EGE-01"
    assert branches[0]["name"] == "İzmir Alsancak"


def test_cross_tenant_sync_rejected(client, setup_multi_tenant_db):
    """Kiracı 1'in oturumu ile Kiracı 2'nin şubesine event sync yapılamaz."""
    t1 = setup_multi_tenant_db["tenant_1"]
    u1 = setup_multi_tenant_db["user_1"]
    b2 = setup_multi_tenant_db["branch_2"]

    token_1 = create_access_token(
        user_id=u1.id,
        tenant_id=t1.id,
        username=u1.username,
        role=u1.role
    )

    headers = {"Authorization": f"Bearer {token_1}"}
    res = client.post(
        "/api/retail/sync/events",
        headers=headers,
        json={
            "branch_id": b2.id, # Kiracı 2'nin şubesi
            "events": []
        }
    )
    assert res.status_code == 404
    assert "bu işletmeye (tenant) ait değil" in res.json()["detail"]


def test_anonymous_access_rejected_with_401(client, setup_multi_tenant_db):
    """
    Kritik Güvenlik Testi:
    Token olmadan yapılan API istekleri (anonim erişim) kesinlikle 401 Unauthorized
    ile reddedilmeli, asla varsayılan admin oturumu sağlanmamalıdır.
    """
    res = client.get("/api/retail/branches")  # Header'da token yok
    assert res.status_code == 401
    assert "Yetkilendirme gereklidir" in res.json()["detail"]

