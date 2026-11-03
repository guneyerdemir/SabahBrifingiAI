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
