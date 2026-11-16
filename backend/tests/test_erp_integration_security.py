"""
Sabah Brifingi AI — ERP Entegrasyon Güvenliği ve Salt Okunur (Read-Only) Mimari Testleri (FAZ 5)
"""
import pytest
from backend.app.adapters.erp.security import (
    validate_read_only_query,
    validate_view_identifier,
    mask_connection_string,
    mask_headers,
    generate_enterprise_dba_script,
    ErpSecurityViolation,
)
from backend.app.adapters.erp.base import BaseErpAdapter
from backend.app.adapters.erp.implementations import LogoErpAdapter, DemoErpSimulator
from backend.app.adapters.erp.api_adapter import ErpRestApiAdapter


class TestErpQueryValidation:
    """SQL sorgularının salt okunurluk analiz testleri."""

    def test_valid_select_queries(self):
        valid_queries = [
            "SELECT * FROM vw_SabahBrifingi_Uretim",
            "SELECT id, Tarih, MakineKodu FROM vw_Mikro_Uretim WHERE Tarih = '2026-11-16'",
            "WITH DailySummary AS (SELECT MakineKodu, SUM(GerceklesenAdet) as total FROM vw_Uretim GROUP BY MakineKodu) SELECT * FROM DailySummary;",
        ]
        for q in valid_queries:
            validate_read_only_query(q)  # Should not raise

    @pytest.mark.parametrize("malicious_query,forbidden_keyword", [
        ("INSERT INTO tbl_erp_uretim (makine_kodu) VALUES ('M1')", "INSERT"),
        ("UPDATE tbl_erp_uretim SET planlanan = 1000", "UPDATE"),
        ("DELETE FROM tbl_erp_durus WHERE id = 1", "DELETE"),
        ("DROP TABLE tbl_erp_siparis", "DROP"),
        ("ALTER TABLE tbl_erp_uretim ADD COLUMN test INT", "ALTER"),
        ("TRUNCATE TABLE tbl_erp_durus", "TRUNCATE"),
        ("EXEC sp_msforeachtable 'DROP TABLE ?'", "EXEC"),
        ("EXECUTE sp_executesql N'SELECT 1'", "EXECUTE"),
        ("SELECT * INTO new_table FROM old_table", "INTO"),
        ("SELECT * FROM uretim FOR UPDATE", "FOR UPDATE"),
        ("BACKUP DATABASE erp_db TO DISK = 'c:\\backup.bak'", "BACKUP"),
    ])
    def test_destructive_queries_rejected(self, malicious_query, forbidden_keyword):
        with pytest.raises(ErpSecurityViolation) as exc_info:
            validate_read_only_query(malicious_query)
        assert "Güvenlik İhlali" in str(exc_info.value)

    def test_semicolon_query_chaining_rejected(self):
        chain_query = "SELECT * FROM vw_uretim; DROP TABLE users;"
        with pytest.raises(ErpSecurityViolation) as exc_info:
            validate_read_only_query(chain_query)
        assert "Güvenlik İhlali" in str(exc_info.value)


class TestErpViewIdentifierValidation:
    """ERP View adlarının SQL enjeksiyonuna karşı doğrulanması testleri."""

    def test_valid_view_identifiers(self):
        valid_names = [
            "vw_SabahBrifingi_Uretim",
            "vw_Mikro_SabahBrifingi_Duruslar",
            "vw_Netsis_Orders_2026",
            "v_production_records_1"
        ]
        for name in valid_names:
            assert validate_view_identifier(name) == name

    @pytest.mark.parametrize("invalid_name", [
        "vw_uretim; DROP TABLE tbl_test;",
        "vw_uretim -- comment",
        "vw uretim with spaces",
        "vw_uretim' OR '1'='1",
        "vw_uretim/*comment*/",
        "DROP",
        "",
        "   ",
    ])
    def test_invalid_view_identifiers_rejected(self, invalid_name):
        with pytest.raises(ErpSecurityViolation):
            validate_view_identifier(invalid_name)

    def test_view_identifier_with_whitelist(self):
        allowed = ["vw_uretim", "vw_durus"]
        assert validate_view_identifier("vw_uretim", allowed_views=allowed) == "vw_uretim"
        with pytest.raises(ErpSecurityViolation):
            validate_view_identifier("vw_siparis", allowed_views=allowed)

    def test_adapter_init_validates_views(self):
        with pytest.raises(ErpSecurityViolation):
            LogoErpAdapter(
                connection_string="sqlite:///:memory:",
                production_view="vw_uretim; DROP TABLE tbl;"
            )


class TestCredentialMaskingAndDbaScripts:
    """Kimlik bilgisi maskeleme ve kurumsal DBA yetkilendirme betikleri testleri."""

    def test_connection_string_masking(self):
        raw_conn = "mssql+pyodbc://sa:P@ssw0rd_SuperSecret!123@192.168.1.100/LOGO_TIGER?driver=ODBC"
        masked = mask_connection_string(raw_conn)
        assert "P@ssw0rd_SuperSecret!123" not in masked
        assert ("sa:***@192.168.1.100" in masked) or ("sa:******@192.168.1.100" in masked)

    def test_headers_masking(self):
        headers = {
            "Authorization": "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9",
            "X-API-KEY": "secret-key-abc-123",
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
        masked = mask_headers(headers)
        assert masked["Authorization"] == "******"
        assert masked["X-API-KEY"] == "******"
        assert masked["Content-Type"] == "application/json"

    def test_mssql_dba_script_generation(self):
        script = generate_enterprise_dba_script(
            db_flavor="MSSQL",
            db_name="MIKRO_DB",
            views=["vw_Uretim", "vw_Durus"],
            username="sabah_reader"
        )
        assert "DENY INSERT, UPDATE, DELETE, EXECUTE TO [sabah_reader]" in script
        assert "GRANT SELECT ON OBJECT::[dbo].[vw_Uretim] TO [sabah_reader]" in script
        assert "GRANT SELECT ON OBJECT::[dbo].[vw_Durus] TO [sabah_reader]" in script

    def test_postgres_dba_script_generation(self):
        script = generate_enterprise_dba_script(
            db_flavor="POSTGRES",
            db_name="erp_prod",
            views=["vw_uretim"],
            username="sb_reader"
        )
        assert "REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM sb_reader" in script
        assert "GRANT SELECT ON TABLE public.vw_uretim TO sb_reader" in script


class TestErpRestApiAdapterReadOnlyEnforcement:
    """ERP REST API adaptörünün salt okunur kural testleri."""

    def test_invalid_base_url_rejected(self):
        with pytest.raises(ErpSecurityViolation):
            ErpRestApiAdapter(base_url="ftp://ftp.erp.local")

    def test_path_traversal_in_endpoint_rejected(self):
        adapter = ErpRestApiAdapter(base_url="https://api.erp.example.com")
        with pytest.raises(ErpSecurityViolation):
            adapter.get("../admin/secrets")

    def test_mutation_methods_strictly_forbidden(self):
        adapter = ErpRestApiAdapter(base_url="https://api.erp.example.com")
        
        with pytest.raises(ErpSecurityViolation) as exc_post:
            adapter.post("production/order", json={"qty": 100})
        assert "POST" in str(exc_post.value)

        with pytest.raises(ErpSecurityViolation) as exc_put:
            adapter.put("orders/1", json={"status": "completed"})
        assert "PUT" in str(exc_put.value)

        with pytest.raises(ErpSecurityViolation) as exc_patch:
            adapter.patch("stock/item", json={"count": 50})
        assert "PATCH" in str(exc_patch.value)

        with pytest.raises(ErpSecurityViolation) as exc_delete:
            adapter.delete("downtime/12")
        assert "DELETE" in str(exc_delete.value)
