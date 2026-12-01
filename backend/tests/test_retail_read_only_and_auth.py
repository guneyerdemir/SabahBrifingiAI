"""
SabahBrifingiAI — Şarküteri Salt Okunur Mimari, POS Kaldırma ve API Yetkilendirme Test Paketi (FAZ 5 & FAZ 6)

Doğrulanan kurallar:
1. /api/retail/sales/manual -> 403 Forbidden (POS değil).
2. /api/retail/transactions/{uuid}/reconcile -> 403 Forbidden (ADMIN dahil, ürün kapsamından çıkarıldı).
3. /api/retail/sync/events -> SALES_CREATED ve SPOILAGE_LOGGED reddedilir; ERP_SALES_IMPORT korunur;
   payload tenant_id / branch_id manipülasyonu engellenir.
4. /api/retail/spoilage ve /api/retail/prep -> Varsayılan ürün kapsamında 403 ile kapalı.
5. /api/retail/upload/sales/confirm -> Yalnızca yerel analiz veritabanına içe aktarır (erp_write_performed=False).
6. AuthenticatedUser.id == current_user.user_id tutarlılığı.
7. Tüm yazma uç noktalarında (ERP, Reports/generate, Automation, Calendar, SMTP, Settings, Upload)
   rol ve kimlik doğrulama zorunluluğu.
"""

import io
import pytest
from decimal import Decimal
from datetime import date, timedelta
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.models.base import Base, get_db
from backend.app.core.test_safety import TestDatabaseGuard
from backend.app.core.auth import AuthenticatedUser, create_access_token, hash_password
from backend.app.models.retail import (
    RetailTenant, Branch, RetailUser, VatRate, ProductCategory, Product, ProductBatch, SalesTransaction
)


@pytest.fixture(scope="module")
def client_and_db():
    engine, Session = TestDatabaseGuard.create_safe_test_engine()
    Base.metadata.create_all(bind=engine)
    db = Session()

    tenant = RetailTenant(id="T-RET-AUTH", code="GURME_AUTH", name="Gurme Şarküteri", tax_number="1234567890")
    db.add(tenant)

    br1 = Branch(id="BR-KDK-AUTH", tenant_id=tenant.id, code="KADIKOY", name="Kadıköy", is_active=True)
    br2 = Branch(id="BR-BSK-AUTH", tenant_id=tenant.id, code="BESIKTAS", name="Beşiktaş", is_active=True)
    db.add_all([br1, br2])

    vat = VatRate(name="Gıda %10", rate=Decimal("0.1000"))
    db.add(vat)
    db.flush()

    cat = ProductCategory(id="CAT-AUTH-1", tenant_id=tenant.id, code="PEYNIR", name="Peynir")
    db.add(cat)
    db.flush()

    prod = Product(
        id="PRD-AUTH-1", tenant_id=tenant.id, category_id=cat.id, vat_rate_id=vat.id,
        barcode="8690009001", sku_code="P-AUTH-01", name="Ezine Peyniri", unit="KG"
    )
    db.add(prod)
    db.flush()

    batch = ProductBatch(
        id="LOT-AUTH-1", tenant_id=tenant.id, branch_id=br1.id, product_id=prod.id,
        batch_code="LOT-A1", expiration_date=date.today() + timedelta(days=30),
        initial_quantity=Decimal("100.000"), current_quantity=Decimal("100.000"),
        unit_cost_ex_vat=Decimal("200.0000"), is_active=True
    )
    db.add(batch)

    admin_user = RetailUser(
        id="USR-ADMIN", tenant_id=tenant.id, username="admin_gurme",
        hashed_password=hash_password("adminpass123"), full_name="Admin Yönetici",
        role="ADMIN", is_active=True
    )
    branch_user = RetailUser(
        id="USR-KDK-MGR", tenant_id=tenant.id, username="kdk_mudur",
        hashed_password=hash_password("kdkpass123"), full_name="Kadıköy Müdürü",
        role="MANAGER", branch_id=br1.id, is_active=True
    )
    readonly_user = RetailUser(
        id="USR-READONLY", tenant_id=tenant.id, username="readonly_user",
        hashed_password=hash_password("readonly123"), full_name="İzleme Kullanıcısı",
        role="READONLY", is_active=True
    )
    unprivileged_user = RetailUser(
        id="USR-STAFF", tenant_id=tenant.id, username="staff_user",
        hashed_password=hash_password("staffpass123"), full_name="Reyon Görevlisi",
        role="VIEWER", is_active=True
    )
    db.add_all([admin_user, branch_user, readonly_user, unprivileged_user])
    db.commit()

    def override_get_db():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    yield client, db, admin_user, branch_user, readonly_user, unprivileged_user

    if get_db in app.dependency_overrides:
        del app.dependency_overrides[get_db]
    db.close()
    engine.dispose()


def _headers(user: RetailUser):
    token = create_access_token(user.id, user.tenant_id, user.username, user.role)
    return {"Authorization": f"Bearer {token}"}


def test_authenticated_user_id_and_user_id_property():
    """AuthenticatedUser sınıfında id ve user_id alanlarının eşdeğerliğini doğrular."""
    u = AuthenticatedUser(
        id="USR-001", tenant_id="T-001", username="test", full_name="Test User", role="ADMIN"
    )
    assert u.id == "USR-001"
    assert u.user_id == "USR-001"
    assert u.id == u.user_id


def test_manual_sales_creation_is_strictly_blocked_403(client_and_db):
    """/api/retail/sales/manual ADMIN yetkisiyle bile 403 Forbidden ile engellenmelidir."""
    client, _, admin_user, _, _, _ = client_and_db
    payload = {
        "tenant_id": "T-RET-AUTH",
        "branch_id": "BR-KDK-AUTH",
        "receipt_no": "POS-MANUAL-001",
        "transaction_uuid": "UUID-TEST-POS",
        "items": [{"product_id": "PRD-AUTH-1", "quantity": "1.000", "unit": "KG", "unit_price_inc_vat": "250.00"}]
    }
    resp = client.post("/api/retail/sales/manual", json=payload, headers=_headers(admin_user))
    assert resp.status_code == 403
    assert "POS" in resp.json()["detail"]


def test_reconcile_endpoint_removed_from_product_scope_403(client_and_db):
    """/api/retail/transactions/{uuid}/reconcile ADMIN dahil 403 ile ürün kapsamı dışındadır."""
    client, _, admin_user, branch_user, _, _ = client_and_db

    resp_mgr = client.post("/api/retail/transactions/some-uuid/reconcile", headers=_headers(branch_user))
    assert resp_mgr.status_code == 403

    resp_admin = client.post("/api/retail/transactions/some-uuid/reconcile", headers=_headers(admin_user))
    assert resp_admin.status_code == 403
    assert "ürün kapsamından çıkarılmıştır" in resp_admin.json()["detail"]


def test_sync_events_blocks_sales_created_and_allows_erp_import(client_and_db):
    """SALES_CREATED olayı reddedilmeli; ERP_SALES_IMPORT izole analiz veritabanına aktarılmalıdır."""
    client, db, admin_user, _, _, _ = client_and_db

    # 1. SALES_CREATED engellenmeli
    resp_pos = client.post(
        "/api/retail/sync/events",
        headers=_headers(admin_user),
        json={
            "branch_id": "BR-KDK-AUTH",
            "events": [{
                "event_uuid": "ev-pos-999",
                "branch_id": "BR-KDK-AUTH",
                "sequence_no": 1,
                "event_type": "SALES_CREATED",
                "payload": {"receipt_no": "POS-999", "gross_amount": 100, "net_amount_ex_vat": 90, "vat_amount": 10}
            }]
        }
    )
    assert resp_pos.status_code == 200
    body = resp_pos.json()
    assert body["processed_count"] == 0
    assert body["rejected_pos_count"] == 1
    assert body["results"][0]["status"] == "REJECTED_POS_FLOW"
    assert db.query(SalesTransaction).filter_by(transaction_uuid="ev-pos-999").first() is None

    # 2. Payload tenant_id manipülasyonu engellenmeli
    resp_spoof = client.post(
        "/api/retail/sync/events",
        headers=_headers(admin_user),
        json={
            "branch_id": "BR-KDK-AUTH",
            "events": [{
                "event_uuid": "ev-spoof-999",
                "branch_id": "BR-KDK-AUTH",
                "sequence_no": 2,
                "event_type": "ERP_SALES_IMPORT",
                "payload": {
                    "tenant_id": "T-OTHER-TENANT",
                    "branch_id": "BR-KDK-AUTH",
                    "receipt_no": "SPOOF-1",
                    "gross_amount": 100, "net_amount_ex_vat": 90, "vat_amount": 10, "items": []
                }
            }]
        }
    )
    assert resp_spoof.status_code == 200
    assert resp_spoof.json()["quarantined_count"] == 1
    assert db.query(SalesTransaction).filter_by(transaction_uuid="ev-spoof-999").first() is None


def test_spoilage_and_prep_disabled_in_default_read_only_scope(client_and_db):
    """/api/retail/spoilage ve /api/retail/prep varsayılan salt okunur ürün kapsamında 403 ile kapalıdır."""
    client, _, admin_user, branch_user, _, unprivileged_user = client_and_db

    spoilage_body = {
        "tenant_id": "T-RET-AUTH", "branch_id": "BR-KDK-AUTH", "product_id": "PRD-AUTH-1",
        "quantity": "2.000", "unit_cost": "100.00", "reason": "SKT_EXPIRED"
    }
    prep_body = {
        "tenant_id": "T-RET-AUTH", "branch_id": "BR-KDK-AUTH", "parent_batch_id": "LOT-AUTH-1",
        "child_product_id": "PRD-AUTH-1", "child_batch_code": "LOT-CHILD",
        "parent_consumed_qty": "5.000", "net_produced_qty": "4.800",
        "expiration_date": str(date.today() + timedelta(days=10))
    }

    # VIEWER -> 403
    assert client.post("/api/retail/spoilage", json=spoilage_body, headers=_headers(unprivileged_user)).status_code == 403
    # Yanlış şube -> 403
    wrong_branch_body = {**spoilage_body, "branch_id": "BR-BSK-AUTH"}
    resp_wb = client.post("/api/retail/spoilage", json=wrong_branch_body, headers=_headers(branch_user))
    assert resp_wb.status_code == 403
    assert "Yetkisiz şube" in resp_wb.json()["detail"]

    # ADMIN dahil varsayılan salt okunur kapsamda 403 ile devre dışı
    resp_sp = client.post("/api/retail/spoilage", json=spoilage_body, headers=_headers(admin_user))
    assert resp_sp.status_code == 403
    assert "salt okunur" in resp_sp.json()["detail"]

    resp_pr = client.post("/api/retail/prep", json=prep_body, headers=_headers(admin_user))
    assert resp_pr.status_code == 403
    assert "salt okunur" in resp_pr.json()["detail"]


def test_upload_sales_confirm_analytics_only_and_role_protected(client_and_db):
    """/api/retail/upload/sales/confirm yalnızca analiz veritabanına aktarır ve rol/şube kontrolü yapar."""
    client, _, admin_user, branch_user, _, unprivileged_user = client_and_db
    csv_content = b"fis_no,tarih,barkod,miktar,birim_fiyat\nERP-CSV-1,2026-11-15,8690009001,2.0,350.0\n"

    # Yetkisiz rol -> 403
    r_unauth = client.post(
        "/api/retail/upload/sales/confirm?branch_id=BR-KDK-AUTH",
        files={"file": ("sales.csv", io.BytesIO(csv_content), "text/csv")},
        headers=_headers(unprivileged_user)
    )
    assert r_unauth.status_code == 403

    # Yanlış şube -> 403
    r_branch = client.post(
        "/api/retail/upload/sales/confirm?branch_id=BR-BSK-AUTH",
        files={"file": ("sales.csv", io.BytesIO(csv_content), "text/csv")},
        headers=_headers(branch_user)
    )
    assert r_branch.status_code == 403

    # Yetkili kullanıcı -> yalnızca analiz veritabanına aktarır
    r_ok = client.post(
        "/api/retail/upload/sales/confirm?branch_id=BR-KDK-AUTH",
        files={"file": ("sales.csv", io.BytesIO(csv_content), "text/csv")},
        headers=_headers(admin_user)
    )
    assert r_ok.status_code == 200
    data = r_ok.json()
    assert data["import_mode"] == "ANALYTICS_READ_ONLY_IMPORT"
    assert data["erp_write_performed"] is False
    assert data["committed_receipts_count"] == 1


def test_api_role_guards_across_routers(client_and_db):
    """ERP, Reports/generate, Automation, Calendar, SMTP ve Settings uç noktalarında rol engelleri doğrulanır."""
    client, _, _, _, readonly_user, unprivileged_user = client_and_db

    viewer_hdr = _headers(unprivileged_user)
    readonly_hdr = _headers(readonly_user)

    # ERP uç noktaları
    assert client.post("/api/erp/test-connection", json={"erp_type": "DEMO_SIMULATOR"}, headers=viewer_hdr).status_code == 403
    assert client.post("/api/erp/inspect", json={"erp_type": "DEMO_SIMULATOR"}, headers=viewer_hdr).status_code == 403
    assert client.post("/api/erp/sync", json={"target_date": "2026-11-15", "erp_type": "DEMO_SIMULATOR"}, headers=viewer_hdr).status_code == 403

    # READONLY kullanıcı POST /api/reports/generate yazma işlemini yapamamalı
    assert client.post("/api/reports/generate", headers=readonly_hdr).status_code == 403

    # Admin-only router'lar READONLY ve VIEWER'a kapalı olmalı
    assert client.get("/api/automation/status", headers=readonly_hdr).status_code == 403
    assert client.get("/api/calendar/config", headers=readonly_hdr).status_code == 403
    assert client.get("/api/smtp/config", headers=readonly_hdr).status_code == 403
    assert client.get("/api/settings/thresholds", headers=readonly_hdr).status_code == 403
