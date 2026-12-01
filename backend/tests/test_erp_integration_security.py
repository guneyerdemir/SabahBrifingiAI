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


class TestErpFailClosedReadOnlyNegativeSuite:
    """
    FAZ 4 — Veritabanı Seviyesinde Salt Okunur & Fail-Closed Negatif Güvenlik Testleri.
    Yalnızca SQL metin regex'i değil, gerçek DB sürücüsü yazma engeli, bağlantı reddi ve
    yetkisiz tablo/izinli view doğrulamalarını test eder.
    """

    @pytest.fixture
    def local_sqlite_erp_db(self, tmp_path):
        """Yerel test SQLite ERP dosyası oluşturur (1 ham tablo + 3 izinli raporlama View'ı)."""
        import sqlite3
        db_file = tmp_path / "mock_erp_source.db"
        raw_conn = sqlite3.connect(str(db_file))
        raw_conn.executescript("""
            CREATE TABLE tbl_erp_uretim (
                id INTEGER PRIMARY KEY,
                tarih TEXT,
                vardiya TEXT,
                makine_kodu TEXT,
                urun_kodu TEXT,
                urun_adi TEXT,
                planlanan INTEGER,
                gerceklesen INTEGER,
                fire INTEGER,
                operator TEXT
            );
            CREATE TABLE tbl_erp_durus (
                id INTEGER PRIMARY KEY,
                tarih TEXT,
                vardiya TEXT,
                makine_kodu TEXT,
                neden TEXT,
                kategori TEXT,
                sure_dk REAL,
                aciklama TEXT
            );
            CREATE TABLE tbl_erp_siparis (
                id INTEGER PRIMARY KEY,
                siparis_no TEXT,
                musteri_adi TEXT,
                urun_kodu TEXT,
                miktar INTEGER,
                sevk_tarihi TEXT,
                sevk_miktari INTEGER,
                durum TEXT
            );
            CREATE TABLE tbl_secret_users (
                id INTEGER PRIMARY KEY,
                username TEXT,
                password_hash TEXT
            );
            INSERT INTO tbl_erp_uretim VALUES
                (1, '2026-11-16', 'Vardiya 1', 'ENJ-01', 'PR-101', 'Braket', 1000, 950, 10, 'Ali');
            INSERT INTO tbl_secret_users VALUES (1, 'erp_admin', 'super_secret_hash');

            CREATE VIEW vw_SabahBrifingi_Uretim AS
                SELECT tarih AS Tarih, vardiya AS Vardiya, makine_kodu AS MakineKodu,
                       urun_kodu AS UrunKodu, urun_adi AS UrunAdi, planlanan AS PlanlananAdet,
                       gerceklesen AS GerceklesenAdet, fire AS FireAdedi, operator AS OperatorAdi
                FROM tbl_erp_uretim;
            CREATE VIEW vw_SabahBrifingi_Duruslar AS
                SELECT tarih AS Tarih, vardiya AS Vardiya, makine_kodu AS MakineKodu,
                       neden AS DurusNedeni, kategori AS DurusKategorisi, sure_dk AS SureDk, aciklama AS Aciklama
                FROM tbl_erp_durus;
            CREATE VIEW vw_SabahBrifingi_Siparisler AS
                SELECT siparis_no AS SiparisNo, musteri_adi AS MusteriAdi, urun_kodu AS UrunKodu,
                       miktar AS Miktar, sevk_tarihi AS SevkTarihi, sevk_miktari AS SevkMiktari, durum AS Durum
                FROM tbl_erp_siparis;
        """)
        raw_conn.commit()
        raw_conn.close()
        return db_file

    def test_01_sqlite_read_only_connection_succeeds(self, local_sqlite_erp_db):
        """1. Salt okunur SQLite bağlantısı (URI mode=ro + PRAGMA query_only=ON) başarılı olmalı."""
        from sqlalchemy import text
        adapter = BaseErpAdapter(connection_string=f"sqlite:///{local_sqlite_erp_db.as_posix()}")
        try:
            res = adapter.test_connection()
            assert res["success"] is True
            assert res["code"] == 200
            with adapter.get_read_only_connection() as conn:
                val = conn.execute(text("PRAGMA query_only")).scalar()
                assert val == 1
        finally:
            if adapter._engine is not None:
                adapter._engine.dispose()

    def test_02_sqlite_insert_rejected_at_db_level(self, local_sqlite_erp_db):
        """2. SQLite INSERT denemesi SQL regex atlatılsa bile veritabanı motoru seviyesinde reddedilmeli."""
        from sqlalchemy import text
        from sqlalchemy.exc import OperationalError
        adapter = BaseErpAdapter(connection_string=f"sqlite:///{local_sqlite_erp_db.as_posix()}")
        try:
            with adapter.get_read_only_connection() as conn:
                with pytest.raises(OperationalError, match="readonly"):
                    conn.execute(text("INSERT INTO tbl_erp_uretim (id, makine_kodu) VALUES (99, 'HACK')"))
        finally:
            if adapter._engine is not None:
                adapter._engine.dispose()

    def test_03_sqlite_update_rejected_at_db_level(self, local_sqlite_erp_db):
        """3. SQLite UPDATE denemesi veritabanı motoru seviyesinde reddedilmeli."""
        from sqlalchemy import text
        from sqlalchemy.exc import OperationalError
        adapter = BaseErpAdapter(connection_string=f"sqlite:///{local_sqlite_erp_db.as_posix()}")
        try:
            with adapter.get_read_only_connection() as conn:
                with pytest.raises(OperationalError, match="readonly"):
                    conn.execute(text("UPDATE tbl_erp_uretim SET planlanan = 9999 WHERE id = 1"))
        finally:
            if adapter._engine is not None:
                adapter._engine.dispose()

    def test_04_sqlite_delete_rejected_at_db_level(self, local_sqlite_erp_db):
        """4. SQLite DELETE denemesi veritabanı motoru seviyesinde reddedilmeli."""
        from sqlalchemy import text
        from sqlalchemy.exc import OperationalError
        adapter = BaseErpAdapter(connection_string=f"sqlite:///{local_sqlite_erp_db.as_posix()}")
        try:
            with adapter.get_read_only_connection() as conn:
                with pytest.raises(OperationalError, match="readonly"):
                    conn.execute(text("DELETE FROM tbl_erp_uretim WHERE id = 1"))
        finally:
            if adapter._engine is not None:
                adapter._engine.dispose()

    def test_05_postgres_read_only_transaction_enforced_and_verified(self):
        """5. PostgreSQL salt okunur transaction modu kurulmalı ve SHOW transaction_read_only='on' doğrulanmalı."""
        from unittest.mock import MagicMock
        from backend.app.adapters.erp.security import enforce_connection_read_only

        executed_sql = []
        mock_conn = MagicMock()

        def _fake_execute(stmt, *args, **kwargs):
            sql_text = str(stmt)
            executed_sql.append(sql_text)
            res = MagicMock()
            if "SHOW transaction_read_only" in sql_text:
                res.scalar.return_value = "on"
            else:
                res.scalar.return_value = None
            return res

        mock_conn.execute.side_effect = _fake_execute
        enforce_connection_read_only(mock_conn, "postgresql")

        assert any("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY" in s for s in executed_sql)
        assert any("SET TRANSACTION READ ONLY" in s for s in executed_sql)
        assert any("SHOW transaction_read_only" in s for s in executed_sql)

    def test_06_postgres_write_attempt_rejected(self):
        """6. PostgreSQL salt okunur transaction'da yazma denemesi reddedilmeli (hem sorgu doğrulama hem DB hatası)."""
        from unittest.mock import MagicMock
        from sqlalchemy import text
        from backend.app.adapters.erp.security import enforce_connection_read_only

        # A. Sorgu doğrulama katmanında red
        with pytest.raises(ErpSecurityViolation):
            validate_read_only_query("INSERT INTO erp_orders (id) VALUES (1)")

        # B. DB katmanında ReadOnlySqlTransaction hatası simülasyonu
        class FakeReadOnlySqlTransaction(Exception):
            pass

        mock_conn = MagicMock()
        def _pg_exec(stmt, *args, **kwargs):
            s = str(stmt)
            res = MagicMock()
            if "SHOW transaction_read_only" in s:
                res.scalar.return_value = "on"
                return res
            if any(cmd in s.upper() for cmd in ("INSERT", "UPDATE", "DELETE")):
                raise FakeReadOnlySqlTransaction("cannot execute INSERT in a read-only transaction")
            return res

        mock_conn.execute.side_effect = _pg_exec
        enforce_connection_read_only(mock_conn, "postgresql")
        with pytest.raises(FakeReadOnlySqlTransaction, match="read-only transaction"):
            mock_conn.execute(text("INSERT INTO erp_orders VALUES (1)"))

    def test_07_read_only_enable_failure_closes_and_rejects_connection(self):
        """7. Salt okunur mod etkinleştirilemezse bağlantı kapatılmalı ve işlem fail-closed reddedilmeli."""
        from unittest.mock import MagicMock, patch
        from backend.app.adapters.erp.security import enforce_connection_read_only

        # A. read_only_enforced=False ile bypass girişimi reddedilmeli
        with pytest.raises(ErpSecurityViolation):
            BaseErpAdapter(connection_string="sqlite:///:memory:", read_only_enforced=False)

        # B. PostgreSQL SHOW transaction_read_only='off' dönerse fail-closed red
        mock_pg = MagicMock()
        mock_res = MagicMock()
        mock_res.scalar.return_value = "off"
        mock_pg.execute.return_value = mock_res
        with pytest.raises(ErpSecurityViolation, match="doğrulanamadı"):
            enforce_connection_read_only(mock_pg, "postgresql")

        # C. Desteklenmeyen sürücüde fail-closed red
        with pytest.raises(ErpSecurityViolation, match="desteklenmeyen"):
            enforce_connection_read_only(MagicMock(), "unknown_db_driver")

        # D. BaseErpAdapter.get_read_only_connection içinde hata oluşursa conn.close() çağrılmalı
        adapter = BaseErpAdapter(connection_string="sqlite:///:memory:")
        fake_conn = MagicMock()
        fake_engine = MagicMock()
        fake_engine.connect.return_value = fake_conn
        fake_engine.dialect.name = "postgresql"
        adapter._engine = fake_engine

        with patch(
            "backend.app.adapters.erp.base.enforce_connection_read_only",
            side_effect=RuntimeError("Driver refused read-only mode")
        ):
            with pytest.raises(ErpSecurityViolation, match="Salt okunur mod kurulamadığı için bağlantı kapatıldı"):
                with adapter.get_read_only_connection():
                    pytest.fail("Bağlantı asla kullanıma açılmamalıydı!")
            fake_conn.close.assert_called_once()

    def test_08_unauthorized_table_access_rejected(self, local_sqlite_erp_db):
        """8. İzinli raporlama View'ları dışındaki ham tablolara erişim reddedilmeli."""
        adapter = BaseErpAdapter(connection_string=f"sqlite:///{local_sqlite_erp_db.as_posix()}")
        try:
            # Ham tabloyu doğrudan sorgulama girişimi engellenmeli
            with pytest.raises(ErpSecurityViolation, match="Yetkisiz tablo/nesne erişimi"):
                adapter.execute_read_only_query("SELECT * FROM tbl_secret_users")

            with pytest.raises(ErpSecurityViolation, match="Yetkisiz tablo/nesne erişimi"):
                adapter.execute_read_only_query("SELECT * FROM tbl_erp_uretim")

            # Ham tablo adını view parametresi olarak verip okumaya çalışma girişimi engellenmeli
            bad_adapter = BaseErpAdapter(
                connection_string=f"sqlite:///{local_sqlite_erp_db.as_posix()}",
                production_view="tbl_secret_users"
            )
            try:
                from datetime import date
                with pytest.raises(ErpSecurityViolation, match="bir View değil"):
                    bad_adapter.extract_production_view(date(2026, 11, 16))
            finally:
                if bad_adapter._engine is not None:
                    bad_adapter._engine.dispose()
        finally:
            if adapter._engine is not None:
                adapter._engine.dispose()

    def test_09_authorized_reporting_view_succeeds(self, local_sqlite_erp_db):
        """9. İzinli raporlama View'ından parametreli salt okunur veri çekme başarılı olmalı."""
        from datetime import date
        adapter = BaseErpAdapter(connection_string=f"sqlite:///{local_sqlite_erp_db.as_posix()}")
        try:
            rows = adapter.extract_production_view(date(2026, 11, 16))
            assert len(rows) == 1
            assert rows[0]["machine_code"] == "ENJ-01"
            assert rows[0]["actual_qty"] == 950

            custom_rows = adapter.execute_read_only_query(
                "SELECT MakineKodu, GerceklesenAdet FROM vw_SabahBrifingi_Uretim WHERE Tarih = :dt",
                {"dt": "2026-11-16"}
            )
            assert len(custom_rows) == 1
            assert custom_rows[0]["MakineKodu"] == "ENJ-01"
        finally:
            if adapter._engine is not None:
                adapter._engine.dispose()
