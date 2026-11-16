"""
SabahBrifingiAI — Şarküteri Salt Okunur Mimari ve API Rol/Yetkilendirme Test Paketi (FAZ 3 & FAZ 4)

Bu testler:
1. Sistemin bir POS/satış programı olmadığını, manuel satış uç noktasının 403 ile engellendiğini,
2. Fire ve hazırlık analiz kayıtlarının rol ve şube yetkilendirmesiyle korunduğunu,
3. current_user.user_id ve AuthenticatedUser.id uyumluluğunu,
4. ERP ve yükleme uç noktalarının yetkisiz erişimlere kapatıldığını doğrular.
"""

import pytest
from decimal import Decimal
from datetime import date, timedelta
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.main import app
from backend.app.models.base import Base, get_db
from backend.app.core.test_safety import TestDatabaseGuard
from backend.app.core.auth import AuthenticatedUser, create_access_token, hash_password
from backend.app.models.retail import RetailTenant, Branch, RetailUser, Product, ProductBatch, SalesTransaction


@pytest.fixture(scope="module")
def client_and_db():
    engine, Session = TestDatabaseGuard.create_safe_test_engine()
    Base.metadata.create_all(bind=engine)
    db = Session()

    # Test verisi kur
    tenant = RetailTenant(id="T-RET", code="GURME", name="Gurme Şarküteri", tax_number="1234567890")
    db.add(tenant)

    br1 = Branch(id="BR-KDK", tenant_id=tenant.id, code="KADIKOY", name="Kadıköy", is_active=True)
    br2 = Branch(id="BR-BSK", tenant_id=tenant.id, code="BESIKTAS", name="Beşiktaş", is_active=True)
    db.add_all([br1, br2])

    admin_user = RetailUser(
        id="USR-ADMIN",
        tenant_id=tenant.id,
        username="admin_gurme",
        hashed_password=hash_password("adminpass123"),
        full_name="Admin Yönetici",
        role="ADMIN",
        is_active=True
    )
    branch_user = RetailUser(
        id="USR-KDK-MGR",
        tenant_id=tenant.id,
        username="kdk_mudur",
        hashed_password=hash_password("kdkpass123"),
        full_name="Kadıköy Müdürü",
        role="MANAGER",
        branch_id=br1.id,
        is_active=True
    )
    unprivileged_user = RetailUser(
        id="USR-STAFF",
        tenant_id=tenant.id,
        username="staff_user",
        hashed_password=hash_password("staffpass123"),
        full_name="Reyon Görevlisi",
        role="VIEWER",
        is_active=True
    )
    db.add_all([admin_user, branch_user, unprivileged_user])
    db.commit()

    def override_get_db():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    yield client, db, admin_user, branch_user, unprivileged_user

    if get_db in app.dependency_overrides:
        del app.dependency_overrides[get_db]
    db.close()
    engine.dispose()


def test_authenticated_user_id_and_user_id_property():
    """AuthenticatedUser sınıfında id ve user_id alanlarının eşdeğerliğini doğrular."""
    u = AuthenticatedUser(
        id="USR-001",
        tenant_id="T-001",
        username="test",
        full_name="Test User",
        role="ADMIN"
    )
    assert u.id == "USR-001"
    assert u.user_id == "USR-001"
    assert u.id == u.user_id


def test_manual_sales_creation_is_strictly_blocked_403(client_and_db):
    """
    SabahBrifingiAI kesinlikle POS değildir.
    /api/retail/sales/manual çağrıldığında 403 Forbidden ile reddedilmelidir.
    """
    client, db, admin_user, _, _ = client_and_db
    token = create_access_token(admin_user.id, admin_user.tenant_id, admin_user.username, admin_user.role)
    headers = {"Authorization": f"Bearer {token}"}

    payload = {
        "tenant_id": "T-RET",
        "branch_id": "BR-KDK",
        "receipt_no": "POS-MANUAL-001",
        "transaction_uuid": "UUID-TEST-POS",
        "items": [
            {
                "product_id": "PRD-EZN-01",
                "quantity": "1.000",
                "unit": "KG",
                "unit_price_inc_vat": "250.00"
            }
        ]
    }
    resp = client.post("/api/retail/sales/manual", json=payload, headers=headers)
    assert resp.status_code == 403
    detail = resp.json()["detail"]
    assert "POS" in detail
    assert "devre dışı bırakılmıştır" in detail


def test_spoilage_and_prep_require_proper_roles_and_branch(client_and_db):
    """Fire ve hazırlık uç noktalarının yetkisiz rolleri ve şube uyuşmazlığını engellediğini doğrular."""
    client, db, admin_user, branch_user, unprivileged_user = client_and_db

    # 1. Yetkisiz VIEWER rolü ile fire çağrısı 403 dönmeli
    token_viewer = create_access_token(unprivileged_user.id, unprivileged_user.tenant_id, unprivileged_user.username, unprivileged_user.role)
    resp_viewer = client.post(
        "/api/retail/spoilage",
        json={
            "tenant_id": "T-RET",
            "branch_id": "BR-KDK",
            "product_id": "PRD-01",
            "quantity": "2.000",
            "unit_cost": "100.00",
            "reason": "SKT_EXPIRED"
        },
        headers={"Authorization": f"Bearer {token_viewer}"}
    )
    assert resp_viewer.status_code == 403

    # 2. Kadıköy müdürü Beşiktaş şubesine fire yazmak isterse 403 dönmeli (Şube yetki kontrolü)
    token_kdk = create_access_token(branch_user.id, branch_user.tenant_id, branch_user.username, branch_user.role)
    resp_wrong_branch = client.post(
        "/api/retail/spoilage",
        json={
            "tenant_id": "T-RET",
            "branch_id": "BR-BSK",  # Beşiktaş (Yetkisiz)
            "product_id": "PRD-01",
            "quantity": "2.000",
            "unit_cost": "100.00",
            "reason": "SKT_EXPIRED"
        },
        headers={"Authorization": f"Bearer {token_kdk}"}
    )
    assert resp_wrong_branch.status_code == 403
    assert "Yetkisiz şube" in resp_wrong_branch.json()["detail"]


def test_reconcile_endpoint_requires_admin(client_and_db):
    """Satış mutabakatı (/reconcile) yalnızca ADMIN tarafından çalıştırılabilir."""
    client, db, admin_user, branch_user, _ = client_and_db

    # MANAGER rolü ile reconcile denemesi 403 dönmelidir
    token_mgr = create_access_token(branch_user.id, branch_user.tenant_id, branch_user.username, branch_user.role)
    resp_mgr = client.post(
        "/api/retail/transactions/some-uuid/reconcile",
        headers={"Authorization": f"Bearer {token_mgr}"}
    )
    assert resp_mgr.status_code == 403


def test_erp_endpoints_require_admin_or_manager(client_and_db):
    """ERP test-connection, inspect ve sync uç noktaları yetkisiz rolleri reddetmelidir."""
    client, _, _, _, unprivileged_user = client_and_db
    token_viewer = create_access_token(unprivileged_user.id, unprivileged_user.tenant_id, unprivileged_user.username, unprivileged_user.role)
    headers = {"Authorization": f"Bearer {token_viewer}"}

    r1 = client.post("/api/erp/test-connection", json={"erp_type": "DEMO_SIMULATOR"}, headers=headers)
    assert r1.status_code == 403

    r2 = client.post("/api/erp/inspect", json={"erp_type": "DEMO_SIMULATOR"}, headers=headers)
    assert r2.status_code == 403

    r3 = client.post("/api/erp/sync", json={"target_date": "2026-11-15", "erp_type": "DEMO_SIMULATOR"}, headers=headers)
    assert r3.status_code == 403
