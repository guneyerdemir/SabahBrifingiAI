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


def test_branch_user_isolation_and_multi_branch_access(caplog):
    """
    Şube bazlı izolasyon, çoklu şube yetkisi, sahte payload reddi, eksik tenant reddi,
    üretim raporu tenant izolasyonu ve güvenlik denetim logu doğrulaması.
    """
    import io
    import json
    import logging
    from decimal import Decimal
    from datetime import timedelta
    from backend.app.models.retail import ProductCategory, Product, ProductBatch, VatRate
    from backend.app.models.production import Tenant as MfgTenant, ProductionRecord, UploadBatch
    from backend.app.core.auth import get_current_user, AuthenticatedUser

    eng = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )
    Base.metadata.create_all(bind=eng)
    LocalSession = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    db = LocalSession()

    # Tenant A (3 şubeli) ve Tenant B (1 şubeli)
    tA = RetailTenant(id="TA-ISO", code="TA_CODE", name="Tenant A Şarküteri")
    tB = RetailTenant(id="TB-ISO", code="TB_CODE", name="Tenant B Şarküteri")
    db.add_all([tA, tB])
    db.flush()

    brA1 = Branch(id="BR-A1", tenant_id=tA.id, code="A1", name="A Şube 1", is_active=True)
    brA2 = Branch(id="BR-A2", tenant_id=tA.id, code="A2", name="A Şube 2", is_active=True)
    brA3 = Branch(id="BR-A3", tenant_id=tA.id, code="A3", name="A Şube 3", is_active=True)
    brB1 = Branch(id="BR-B1", tenant_id=tB.id, code="B1", name="B Şube 1", is_active=True)
    db.add_all([brA1, brA2, brA3, brB1])
    db.flush()

    vat = VatRate(name="Gıda %10", rate=Decimal("0.1000"))
    db.add(vat)
    db.flush()
    catA = ProductCategory(id="CAT-A", tenant_id=tA.id, code="PEY", name="Peynir")
    db.add(catA)
    db.flush()
    prodA = Product(
        id="PRD-A1", tenant_id=tA.id, category_id=catA.id, vat_rate_id=vat.id,
        barcode="8691111111", sku_code="SKU-A1", name="A Peyniri", unit="KG"
    )
    db.add(prodA)
    db.flush()

    # SKT riskli partiler: BR-A1 ve BR-A2
    db.add_all([
        ProductBatch(
            id="LOT-A1", tenant_id=tA.id, branch_id=brA1.id, product_id=prodA.id,
            batch_code="L-A1", expiration_date=date.today() + timedelta(days=2),
            initial_quantity=Decimal("10.000"), current_quantity=Decimal("10.000"),
            unit_cost_ex_vat=Decimal("100.0000"), is_active=True
        ),
        ProductBatch(
            id="LOT-A2", tenant_id=tA.id, branch_id=brA2.id, product_id=prodA.id,
            batch_code="L-A2", expiration_date=date.today() + timedelta(days=2),
            initial_quantity=Decimal("20.000"), current_quantity=Decimal("20.000"),
            unit_cost_ex_vat=Decimal("100.0000"), is_active=True
        ),
    ])

    # Kullanıcılar
    usr_a1 = RetailUser(
        id="U-A1", tenant_id=tA.id, branch_id=brA1.id,
        username="mgr_a1", full_name="Şube A1 Müdürü",
        hashed_password=hash_password("Pass123!"), role="MANAGER", is_active=True
    )
    usr_a_reg = RetailUser(
        id="U-AREG", tenant_id=tA.id, branch_id=None,
        username="regional_a", full_name="Bölge Müdürü A1+A2",
        hashed_password=hash_password("Pass123!"), role="MANAGER", is_active=True
    )
    usr_b1 = RetailUser(
        id="U-B1", tenant_id=tB.id, branch_id=brB1.id,
        username="owner_b1", full_name="Tenant B Sahibi",
        hashed_password=hash_password("Pass123!"), role="OWNER", is_active=True
    )
    db.add_all([usr_a1, usr_a_reg, usr_b1])

    # Üretim tarafında iki ayrı tenant ve kayıt
    mfgA = MfgTenant(id=tA.id, name="Fabrika A")
    mfgB = MfgTenant(id=tB.id, name="Fabrika B")
    db.add_all([mfgA, mfgB])
    db.flush()
    ubA = UploadBatch(id="UB-A", tenant_id=tA.id, file_name="a.csv", file_hash="hA", dataset_type="PRODUCTION")
    ubB = UploadBatch(id="UB-B", tenant_id=tB.id, file_name="b.csv", file_hash="hB", dataset_type="PRODUCTION")
    db.add_all([ubA, ubB])
    db.flush()
    db.add(ProductionRecord(
        batch_id=ubA.id, tenant_id=tA.id, record_date=date(2026, 11, 10),
        machine_code="M-A1", planned_qty=Decimal("1000.000"), actual_qty=Decimal("950.000"), scrap_qty=Decimal("10.000")
    ))
    db.add(ProductionRecord(
        batch_id=ubB.id, tenant_id=tB.id, record_date=date(2026, 11, 10),
        machine_code="M-B1", planned_qty=Decimal("5000.000"), actual_qty=Decimal("4000.000"), scrap_qty=Decimal("200.000")
    ))
    db.commit()

    def _override_db():
        s = LocalSession()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_db
    tc = TestClient(app)

    try:
        tok_a1 = create_access_token(usr_a1.id, tA.id, usr_a1.username, usr_a1.role)
        tok_reg = create_access_token(
            usr_a_reg.id, tA.id, usr_a_reg.username, usr_a_reg.role,
            authorized_branch_ids=[brA1.id, brA2.id]
        )
        tok_b1 = create_access_token(usr_b1.id, tB.id, usr_b1.username, usr_b1.role)

        # 1. Şube A1 kullanıcısı yalnızca BR-A1 brifingini ve SKT uyarılarını görmeli (BR-A2 sızmamalı)
        r_brf_a1 = tc.get("/api/retail/briefing/latest", headers={"Authorization": f"Bearer {tok_a1}"})
        assert r_brf_a1.status_code == 200
        body_a1 = r_brf_a1.json()
        assert body_a1["total_branches_count"] == 1
        assert all(s["branch_name"] == "A Şube 1" for s in body_a1["skt_alerts"])

        # 2. Şube A1 kullanıcısı Şube A2 brifingini isterse 403 + güvenlik logu
        with caplog.at_level(logging.WARNING, logger="sabahbrifingi.security.audit"):
            r_forbid = tc.get(
                f"/api/retail/briefing/latest?branch_id={brA2.id}",
                headers={"Authorization": f"Bearer {tok_a1}"}
            )
            assert r_forbid.status_code == 403
            assert any("UNAUTHORIZED_BRANCH_ACCESS" in rec.message for rec in caplog.records)

        # 3. Şube A1 kullanıcısı yetkisiz BR-A2 üzerinden ERP sync yapamamalı (403)
        r_sync_forbid = tc.post(
            "/api/retail/sync/events",
            headers={"Authorization": f"Bearer {tok_a1}"},
            json={"branch_id": brA2.id, "events": []}
        )
        assert r_sync_forbid.status_code == 403

        # 4. Payload içerisinde sahte tenant_id / branch_id gönderildiğinde işlem karantinaya alınmalı ve loglanmalı
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger="sabahbrifingi.security.audit"):
            r_spoof = tc.post(
                "/api/retail/sync/events",
                headers={"Authorization": f"Bearer {tok_a1}"},
                json={
                    "branch_id": brA1.id,
                    "events": [
                        {
                            "event_uuid": "ev-spoof-tenant-1",
                            "branch_id": brA1.id,
                            "sequence_no": 1,
                            "event_type": "ERP_SALES_IMPORT",
                            "payload": {"tenant_id": tB.id, "receipt_no": "R-SPOOF-1"}
                        },
                        {
                            "event_uuid": "ev-spoof-branch-2",
                            "branch_id": brA1.id,
                            "sequence_no": 2,
                            "event_type": "ERP_SALES_IMPORT",
                            "payload": {"branch_id": brA2.id, "receipt_no": "R-SPOOF-2"}
                        }
                    ]
                }
            )
            assert r_spoof.status_code == 200
            sp_data = r_spoof.json()
            assert sp_data["processed_count"] == 0
            assert sp_data["quarantined_count"] == 2
            assert any("ERP_SYNC_PAYLOAD_TENANT_SPOOF" in rec.message for rec in caplog.records)
            assert any("ERP_SYNC_PAYLOAD_BRANCH_SPOOF" in rec.message for rec in caplog.records)

        # 5. Çoklu şube yetkili bölge müdürü A1 ve A2'yi görebilmeli ama A3'ü görememeli
        r_reg_branches = tc.get("/api/retail/branches", headers={"Authorization": f"Bearer {tok_reg}"})
        assert r_reg_branches.status_code == 200
        reg_codes = {b["code"] for b in r_reg_branches.json()}
        assert reg_codes == {"A1", "A2"}

        r_reg_a2 = tc.get(
            f"/api/retail/briefing/latest?branch_id={brA2.id}",
            headers={"Authorization": f"Bearer {tok_reg}"}
        )
        assert r_reg_a2.status_code == 200

        r_reg_a3 = tc.get(
            f"/api/retail/briefing/latest?branch_id={brA3.id}",
            headers={"Authorization": f"Bearer {tok_reg}"}
        )
        assert r_reg_a3.status_code == 403

        # 6. Üretim raporlarında Tenant A yalnızca Fabrika A verisini (1000 planlı),
        # Tenant B yalnızca Fabrika B verisini (5000 planlı) görmeli; çapraz erişim 403 olmalı
        r_mfg_a = tc.post("/api/reports/generate?target_date=2026-11-10", headers={"Authorization": f"Bearer {tok_a1}"})
        assert r_mfg_a.status_code == 200
        assert float(r_mfg_a.json()["total_planned_qty"]) == 1000.0

        r_mfg_b = tc.post("/api/reports/generate?target_date=2026-11-10", headers={"Authorization": f"Bearer {tok_b1}"})
        assert r_mfg_b.status_code == 200
        assert float(r_mfg_b.json()["total_planned_qty"]) == 5000.0

        r_mfg_cross = tc.get(
            f"/api/reports/history?client_tenant_id={tB.id}",
            headers={"Authorization": f"Bearer {tok_a1}"}
        )
        assert r_mfg_cross.status_code == 403

        # 7. Eksik (boş) tenant kimliğiyle hassas işlem reddedilmeli (403)
        app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
            id="U-EMPTY", tenant_id="", username="no_tenant", full_name="Boş Tenant", role="ADMIN"
        )
        r_empty_retail = tc.get("/api/retail/branches")
        assert r_empty_retail.status_code == 403
        r_empty_mfg = tc.get("/api/reports/history")
        assert r_empty_mfg.status_code == 403
    finally:
        app.dependency_overrides.clear()
        db.close()
        eng.dispose()

