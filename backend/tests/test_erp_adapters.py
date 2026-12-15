import pytest
from datetime import date
from backend.app.adapters.erp.security import (
    validate_read_only_query,
    ErpSecurityViolation,
)
from backend.app.adapters.erp.implementations import DemoErpSimulator


def test_erp_security_validator_allows_valid_selects():
    valid_queries = [
        "SELECT * FROM vw_SabahBrifingi_Uretim WHERE Tarih = '2026-10-02'",
        "SELECT MakineKodu, SUM(GerceklesenAdet) FROM vw_SabahBrifingi_Uretim GROUP BY MakineKodu",
        "WITH RankedOrders AS (SELECT order_no FROM tbl_orders) SELECT * FROM RankedOrders",
        "   select top 100 * from vw_view  ",
    ]
    for q in valid_queries:
        validate_read_only_query(q)  # Hata fırlatmamalı


def test_erp_security_validator_blocks_dml_and_ddl():
    forbidden_queries = [
        "DROP TABLE users",
        "INSERT INTO production_records VALUES (1, 2, 3)",
        "UPDATE settings SET val = 'x'",
        "DELETE FROM orders WHERE id = 1",
        "TRUNCATE TABLE production_logs",
        "ALTER TABLE machines ADD COLUMN foo INT",
        "CREATE TABLE test (id INT)",
        "EXEC sp_executesql 'SELECT 1'",
        "SELECT * FROM users; DROP TABLE users; --",
        "MERGE INTO tbl_target USING tbl_source ON id=id",
    ]
    for q in forbidden_queries:
        with pytest.raises(ErpSecurityViolation):
            validate_read_only_query(q)


def test_demo_erp_simulator_lifecycle():
    sim = DemoErpSimulator(db_path=":memory:")
    
    # Bağlantı testi
    conn_res = sim.test_connection()
    assert conn_res["success"] is True
    assert conn_res["code"] == 200

    # Şema denetimi
    inspect_res = sim.inspect()
    assert inspect_res["erp_type"] == "DEMO_SIMULATOR"
    assert inspect_res["all_views_ready"] is True
    assert "vw_SabahBrifingi_Uretim" in inspect_res["views"]

    # Veri tohumlama ve çekme
    test_date = date(2026, 10, 2)
    sim.seed_data_for_date(test_date)

    extracted = sim.extract_all(test_date)
    assert extracted["source_type"] == "ERP_SQL_VIEW"
    assert extracted["production_count"] > 0
    assert extracted["downtime_count"] > 0
    assert extracted["order_count"] > 0

    # Üretim kayıtlarını kontrol et
    p_first = extracted["production_records"][0]
    assert "machine_code" in p_first
    assert "planned_qty" in p_first
    assert "actual_qty" in p_first


def test_erp_rest_api_adapter_retry_idempotency_quarantine_and_status():
    """
    Sentetik mock ERP API üzerinde:
    - Salt okunur koruma (POST/PUT/DELETE/PATCH reddi)
    - Timeout / 503 sonrası kontrollü retry
    - Tenant / şube doğrulaması ve hatalı kayıt karantinası
    - Idempotency (mükerrer kayıt engeli) ve senkronizasyon geçmişi
    - Kimlik bilgilerinin repr ve hata mesajlarında gizlenmesi
    """
    from unittest.mock import patch, MagicMock
    from backend.app.adapters.erp.api_adapter import ErpRestApiAdapter

    adapter = ErpRestApiAdapter(
        base_url="https://mock-erp.local/api/v1",
        auth_token="erp_secret_bearer_token_999",
        api_key="erp_secret_api_key_888",
        timeout=5,
        max_retries=2,
        backoff_base=0.0,
        tenant_id="T-ERP-1",
        branch_id="BR-ERP-1"
    )

    # Kimlik bilgileri repr içinde görünmemeli
    assert "erp_secret_bearer_token_999" not in repr(adapter)
    assert "erp_secret_api_key_888" not in repr(adapter)

    # Yazma metodları kesinlikle yasak
    for method in ("post", "put", "delete", "patch"):
        with pytest.raises(ErpSecurityViolation):
            getattr(adapter, method)("sales", json={})

    # Retry: ilk çağrı 503, ikinci çağrı 200
    call_counter = {"n": 0}

    def _mock_get_health(url, headers=None, params=None, timeout=None):
        call_counter["n"] += 1
        resp = MagicMock()
        if call_counter["n"] == 1:
            resp.status_code = 503
            return resp
        resp.status_code = 200
        resp.raise_for_status.return_value = None
        resp.json.return_value = {"status": "healthy"}
        return resp

    with patch("backend.app.adapters.erp.api_adapter.httpx.get", side_effect=_mock_get_health):
        conn = adapter.test_connection("health")
        assert conn["connected"] is True
        assert conn["read_only_enforced"] is True
        assert call_counter["n"] == 2
        assert adapter.get_connection_status()["connected"] is True

    # Veri çekme + tenant/branch doğrulama + karantina + idempotency
    payload_batch = {
        "items": [
            {"id": "DOC-1", "tenant_id": "T-ERP-1", "branch_id": "BR-ERP-1", "receipt_no": "R1", "amount": "100.00"},
            {"id": "DOC-2", "tenant_id": "T-OTHER", "branch_id": "BR-ERP-1", "receipt_no": "R2", "amount": "200.00"},  # Yanlış tenant -> karantina
            {"id": "DOC-3", "tenant_id": "T-ERP-1", "branch_id": "BR-OTHER", "receipt_no": "R3", "amount": "300.00"},  # Yanlış şube -> karantina
            {"id": "DOC-4", "tenant_id": "T-ERP-1", "branch_id": "BR-ERP-1", "receipt_no": "", "amount": "50.00"},      # Eksik alan -> karantina
            {"id": "DOC-1", "tenant_id": "T-ERP-1", "branch_id": "BR-ERP-1", "receipt_no": "R1", "amount": "100.00"},  # Mükerrer -> duplicate
        ]
    }

    def _mock_get_sales(url, headers=None, params=None, timeout=None):
        resp = MagicMock()
        resp.status_code = 200
        resp.raise_for_status.return_value = None
        resp.json.return_value = payload_batch
        return resp

    with patch("backend.app.adapters.erp.api_adapter.httpx.get", side_effect=_mock_get_sales):
        res1 = adapter.fetch_and_validate_records(
            "sales/daily", required_fields=["receipt_no", "amount"], id_field="id"
        )
        assert res1["status"] == "PARTIAL"
        assert res1["valid_count"] == 1
        assert res1["duplicate_count"] == 1
        assert res1["quarantined_count"] == 3
        assert res1["valid_records"][0]["id"] == "DOC-1"

        # Aynı batch tekrar çekilirse DOC-1 idempotent olarak tekrar işlenmemeli
        res2 = adapter.fetch_and_validate_records(
            "sales/daily", required_fields=["receipt_no", "amount"], id_field="id"
        )
        assert res2["valid_count"] == 0
        assert res2["duplicate_count"] == 2
        assert len(adapter.get_sync_history()) == 2
