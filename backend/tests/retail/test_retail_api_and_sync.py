"""
SabahBrifingiAI Retail Edition — Paket 5 API ve Senkronizasyon Testleri
FastAPI uç noktalarını, idempotent olay eşitlemeyi, manuel satış ve PDF indirmeyi test eder.
"""

import pytest
from decimal import Decimal
from datetime import date, datetime, timedelta
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.main import app
from backend.app.models.base import Base, get_db
from backend.app.models.retail import (
    RetailTenant, Branch, VatRate, ProductCategory, Product, ProductBatch,
    SalesTransaction, RetailUser
)
from backend.app.core.auth import hash_password, create_access_token

# Test DB Setup with StaticPool so all threads/sessions share the same in-memory SQLite DB
test_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
    echo=False
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
Base.metadata.create_all(bind=test_engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def setup_test_retail_data():
    app.dependency_overrides[get_db] = override_get_db
    db = TestingSessionLocal()
    tenant = RetailTenant(code="TENANT_API", name="Lezzet Şarküteri A.Ş.")
    db.add(tenant)
    db.flush()

    branch = Branch(
        tenant_id=tenant.id, code="KADIKOY", name="Kadıköy Şubesi",
        target_daily_turnover=Decimal("50000.00"),
        last_sync_at=datetime.utcnow()
    )
    db.add(branch)

    vat = VatRate(name="Gıda", rate=Decimal("0.0100"))
    db.add(vat)

    cat = ProductCategory(tenant_id=tenant.id, code="PEYNIR", name="Peynirler")
    db.add(cat)
    db.flush()

    product = Product(
        tenant_id=tenant.id, category_id=cat.id, vat_rate_id=vat.id,
        barcode="869001001", sku_code="P-KASAR-01", name="Eski Kaşar", unit="KG"
    )
    db.add(product)
    db.flush()

    batch = ProductBatch(
        tenant_id=tenant.id, branch_id=branch.id, product_id=product.id,
        batch_code="LOT-API-1", expiration_date=date.today() + timedelta(days=5),
        initial_quantity=Decimal("50.000"), current_quantity=Decimal("50.000"),
        unit_cost_ex_vat=Decimal("220.0000"), is_active=True
    )
    db.add(batch)

    # Dün için bir fiş ekle
    yest = date.today() - timedelta(days=1)
    tx = SalesTransaction(
        tenant_id=tenant.id, branch_id=branch.id, receipt_no="FIS-API-1",
        transaction_uuid="tx-api-uuid-1",
        transaction_time=datetime.combine(yest, datetime.min.time()) + timedelta(hours=12),
        gross_amount=Decimal("1200.00"), discount_amount=Decimal("0.00"),
        net_amount_ex_vat=Decimal("1188.12"), vat_amount=Decimal("11.88"),
        total_cost_amount=Decimal("700.00"), status="COMPLETED"
    )
    db.add(tx)

    user = RetailUser(
        tenant_id=tenant.id,
        branch_id=branch.id,
        username="api_test_user",
        full_name="API Test Kullanıcısı",
        hashed_password=hash_password("Test1234!"),
        role="OWNER"
    )
    db.add(user)
    db.commit()
    db.close()


def get_auth_headers():
    db = TestingSessionLocal()
    user = db.query(RetailUser).filter_by(username="api_test_user").first()
    token = create_access_token(
        user_id=user.id,
        tenant_id=user.tenant_id,
        username=user.username,
        role=user.role
    )
    db.close()
    return {"Authorization": f"Bearer {token}"}


def test_api_get_latest_briefing():
    resp = client.get("/api/retail/briefing/latest", headers=get_auth_headers())
    assert resp.status_code == 200
    data = resp.json()
    assert "chain_summary" in data
    assert "branches" in data
    assert "ai_narrative" in data
    assert data["chain_summary"]["gross_turnover"] >= 1200.0


def test_api_download_briefing_pdf():
    resp = client.get("/api/retail/briefing/pdf", headers=get_auth_headers())
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert len(resp.content) > 1000


def test_api_sync_events_idempotency():
    db = TestingSessionLocal()
    branch = db.query(Branch).first()
    product = db.query(Product).first()
    db.close()

    # 1. POS olayı (SALES_CREATED) kesin olarak reddedilmeli ve satış kaydı oluşturmamalı
    pos_payload = {
        "branch_id": branch.id,
        "events": [
            {
                "event_uuid": "pos-blocked-uuid-0001",
                "branch_id": branch.id,
                "sequence_no": 1,
                "event_type": "SALES_CREATED",
                "payload": {
                    "tenant_id": branch.tenant_id,
                    "branch_id": branch.id,
                    "receipt_no": "POS-FIS-1",
                    "gross_amount": 350.0,
                    "net_amount_ex_vat": 346.53,
                    "vat_amount": 3.47,
                    "items": []
                }
            }
        ]
    }
    resp_pos = client.post("/api/retail/sync/events", json=pos_payload, headers=get_auth_headers())
    assert resp_pos.status_code == 200
    res_pos = resp_pos.json()
    assert res_pos["processed_count"] == 0
    assert res_pos["rejected_pos_count"] == 1
    assert res_pos["results"][0]["status"] == "REJECTED_POS_FLOW"

    # 2. ERP analiz veri aktarımı (ERP_SALES_IMPORT) idempotent olarak çalışmalı
    ev_uuid = "sync-erp-import-uuid-9999"
    erp_payload = {
        "branch_id": branch.id,
        "events": [
            {
                "event_uuid": ev_uuid,
                "branch_id": branch.id,
                "sequence_no": 2,
                "event_type": "ERP_SALES_IMPORT",
                "payload": {
                    "tenant_id": branch.tenant_id,
                    "branch_id": branch.id,
                    "receipt_no": "ERP-BLG-1",
                    "gross_amount": 350.0,
                    "net_amount_ex_vat": 346.53,
                    "vat_amount": 3.47,
                    "items": [
                        {
                            "product_id": product.id,
                            "quantity": 1.0,
                            "unit": "KG",
                            "unit_price_inc_vat": 350.0,
                            "net_amount_ex_vat": 346.53,
                            "vat_rate": 0.01
                        }
                    ]
                }
            }
        ]
    }

    resp1 = client.post("/api/retail/sync/events", json=erp_payload, headers=get_auth_headers())
    assert resp1.status_code == 200
    res1 = resp1.json()
    assert res1["processed_count"] == 1
    assert res1["already_processed_count"] == 0

    # İkinci gönderim (Aynı paket tekrar yollandı) -> Idempotent koruması
    resp2 = client.post("/api/retail/sync/events", json=erp_payload, headers=get_auth_headers())
    assert resp2.status_code == 200
    res2 = resp2.json()
    assert res2["processed_count"] == 0
    assert res2["already_processed_count"] == 1


def test_api_manual_sale_fefo():
    db = TestingSessionLocal()
    branch = db.query(Branch).first()
    product = db.query(Product).first()
    db.close()

    body = {
        "tenant_id": branch.tenant_id,
        "branch_id": branch.id,
        "receipt_no": "MANUAL-001",
        "transaction_uuid": "manual-uuid-001",
        "payment_method": "CASH",
        "items": [
            {
                "product_id": product.id,
                "quantity": "2.000",
                "unit": "KG",
                "unit_price_inc_vat": "400.0000",
                "discount_amount": "0.00"
            }
        ]
    }
    resp = client.post("/api/retail/sales/manual", json=body, headers=get_auth_headers())
    # SabahBrifingiAI bir POS olmadığı için manuel satış oluşturma 403 ile engellenmelidir
    assert resp.status_code == 403
    assert "POS" in resp.json()["detail"]
