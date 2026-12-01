"""
Sabah Brifingi AI — Somut ERP Adaptörleri (Logo, Mikro, Netsis, Generic, Demo Simulator)
"""
from typing import Dict, Any, Optional
from datetime import date
from sqlalchemy import text
from backend.app.adapters.erp.base import BaseErpAdapter


class LogoErpAdapter(BaseErpAdapter):
    """
    Logo Tiger ve Logo GO ERP sistemleri için MS SQL View adaptörü.
    Örnek bağlantı: mssql+pyodbc://readonly:pass@192.168.1.50/LOGO_TIGER?driver=ODBC+Driver+17+for+SQL+Server
    """
    def __init__(
        self,
        connection_string: str,
        production_view: str = "vw_SabahBrifingi_Uretim",
        downtime_view: str = "vw_SabahBrifingi_Duruslar",
        orders_view: str = "vw_SabahBrifingi_Siparisler",
    ):
        super().__init__(
            connection_string=connection_string,
            production_view=production_view,
            downtime_view=downtime_view,
            orders_view=orders_view,
        )

    def inspect(self) -> Dict[str, Any]:
        return {
            "erp_type": "LOGO_ERP",
            "description": "Logo Tiger / GO SQL Görünümleri",
            **self.inspect_views()
        }


class MikroErpAdapter(BaseErpAdapter):
    """
    Mikro v15 / v16 / v17 ERP sistemleri için MS SQL View adaptörü.
    """
    def __init__(
        self,
        connection_string: str,
        production_view: str = "vw_Mikro_SabahBrifingi_Uretim",
        downtime_view: str = "vw_Mikro_SabahBrifingi_Duruslar",
        orders_view: str = "vw_Mikro_SabahBrifingi_Siparisler",
    ):
        super().__init__(
            connection_string=connection_string,
            production_view=production_view,
            downtime_view=downtime_view,
            orders_view=orders_view,
        )

    def inspect(self) -> Dict[str, Any]:
        return {
            "erp_type": "MIKRO_ERP",
            "description": "Mikro Yazılım v15/v16/v17 SQL Görünümleri",
            **self.inspect_views()
        }


class NetsisErpAdapter(BaseErpAdapter):
    """
    Netsis Standard / Enterprise ERP sistemleri için SQL View adaptörü.
    """
    def __init__(
        self,
        connection_string: str,
        production_view: str = "vw_Netsis_SabahBrifingi_Uretim",
        downtime_view: str = "vw_Netsis_SabahBrifingi_Duruslar",
        orders_view: str = "vw_Netsis_SabahBrifingi_Siparisler",
    ):
        super().__init__(
            connection_string=connection_string,
            production_view=production_view,
            downtime_view=downtime_view,
            orders_view=orders_view,
        )

    def inspect(self) -> Dict[str, Any]:
        return {
            "erp_type": "NETSIS_ERP",
            "description": "Netsis ERP SQL Görünümleri",
            **self.inspect_views()
        }


class GenericSqlAdapter(BaseErpAdapter):
    """
    Herhangi bir ilişkisel veritabanı (PostgreSQL, MSSQL, MySQL, Oracle vb.) için esnek SQL View adaptörü.
    """
    def __init__(
        self,
        connection_string: str,
        production_view: str = "vw_SabahBrifingi_Uretim",
        downtime_view: str = "vw_SabahBrifingi_Duruslar",
        orders_view: str = "vw_SabahBrifingi_Siparisler",
    ):
        super().__init__(
            connection_string=connection_string,
            production_view=production_view,
            downtime_view=downtime_view,
            orders_view=orders_view,
        )

    def inspect(self) -> Dict[str, Any]:
        return {
            "erp_type": "GENERIC_SQL",
            "description": "Özel Veritabanı SQL Görünümü Adaptörü",
            **self.inspect_views()
        }


class DemoErpSimulator(BaseErpAdapter):
    """
    Test ve gösterim amaçlı yerel SQLite ERP simülatörü.
    Harici bir MS SQL sunucusu gerektirmeden tam ERP senkronizasyon akışını simüle eder.
    """
    def __init__(self, db_path: str = ":memory:"):
        super().__init__(
            connection_string=f"sqlite:///{db_path}" if db_path != ":memory:" else "sqlite:///:memory:",
            production_view="vw_SabahBrifingi_Uretim",
            downtime_view="vw_SabahBrifingi_Duruslar",
            orders_view="vw_SabahBrifingi_Siparisler",
        )
        self._init_demo_tables()

    def _init_demo_tables(self):
        """Örnek veritabanı tablolarını ve view'larını oluşturur (yalnızca yerel demo simülatörü)."""
        with self.engine.connect() as conn:
            conn.execute(text("PRAGMA query_only = OFF"))
            try:
                conn.execute(text("""
                    CREATE TABLE IF NOT EXISTS tbl_erp_uretim (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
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
                """))
                conn.execute(text("""
                    CREATE TABLE IF NOT EXISTS tbl_erp_durus (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        tarih TEXT,
                        vardiya TEXT,
                        makine_kodu TEXT,
                        neden TEXT,
                        kategori TEXT,
                        sure_dk REAL,
                        aciklama TEXT
                    );
                """))
                conn.execute(text("""
                    CREATE TABLE IF NOT EXISTS tbl_erp_siparis (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        siparis_no TEXT,
                        musteri_adi TEXT,
                        urun_kodu TEXT,
                        miktar INTEGER,
                        sevk_tarihi TEXT,
                        sevk_miktari INTEGER,
                        durum TEXT
                    );
                """))

                # View'ları oluştur
                conn.execute(text("""
                    CREATE VIEW IF NOT EXISTS vw_SabahBrifingi_Uretim AS
                    SELECT
                        tarih AS Tarih,
                        vardiya AS Vardiya,
                        makine_kodu AS MakineKodu,
                        urun_kodu AS UrunKodu,
                        urun_adi AS UrunAdi,
                        planlanan AS PlanlananAdet,
                        gerceklesen AS GerceklesenAdet,
                        fire AS FireAdedi,
                        operator AS OperatorAdi
                    FROM tbl_erp_uretim;
                """))
                conn.execute(text("""
                    CREATE VIEW IF NOT EXISTS vw_SabahBrifingi_Duruslar AS
                    SELECT
                        tarih AS Tarih,
                        vardiya AS Vardiya,
                        makine_kodu AS MakineKodu,
                        neden AS DurusNedeni,
                        kategori AS DurusKategorisi,
                        sure_dk AS SureDk,
                        aciklama AS Aciklama
                    FROM tbl_erp_durus;
                """))
                conn.execute(text("""
                    CREATE VIEW IF NOT EXISTS vw_SabahBrifingi_Siparisler AS
                    SELECT
                        siparis_no AS SiparisNo,
                        musteri_adi AS MusteriAdi,
                        urun_kodu AS UrunKodu,
                        miktar AS Miktar,
                        sevk_tarihi AS SevkTarihi,
                        sevk_miktari AS SevkMiktari,
                        durum AS Durum
                    FROM tbl_erp_siparis;
                """))
                conn.commit()
            finally:
                conn.execute(text("PRAGMA query_only = ON"))

    def seed_data_for_date(self, target_date: date):
        """Belirtilen gün için gerçekçi demo üretim, duruş ve sipariş verisi yükler."""
        d_str = target_date.strftime("%Y-%m-%d")
        with self.engine.connect() as conn:
            conn.execute(text("PRAGMA query_only = OFF"))
            try:
                # Temizle
                conn.execute(text("DELETE FROM tbl_erp_uretim WHERE tarih = :d"), {"d": d_str})
                conn.execute(text("DELETE FROM tbl_erp_durus WHERE tarih = :d"), {"d": d_str})
                conn.execute(text("DELETE FROM tbl_erp_siparis"))

                # Üretim verisi ekle
                conn.execute(text("""
                    INSERT INTO tbl_erp_uretim (tarih, vardiya, makine_kodu, urun_kodu, urun_adi, planlanan, gerceklesen, fire, operator)
                    VALUES
                    (:d, '1. Vardiya', 'ENJ-01', 'PR-101', 'Otomotiv Braket', 1500, 1420, 25, 'Ahmet Yılmaz'),
                    (:d, '1. Vardiya', 'ENJ-02', 'PR-202', 'Gövde Kapağı', 1200, 1150, 40, 'Mehmet Kaya'),
                    (:d, '2. Vardiya', 'ENJ-01', 'PR-101', 'Otomotiv Braket', 1500, 1250, 65, 'Ali Demir'),
                    (:d, '2. Vardiya', 'CNC-01', 'PR-303', 'Rulman Yatağı', 500, 380, 45, 'Caner Erkin'),
                    (:d, '3. Vardiya', 'ENJ-02', 'PR-202', 'Gövde Kapağı', 1200, 1180, 15, 'Burak Şahin');
                """), {"d": d_str})

                # Duruş verisi ekle
                conn.execute(text("""
                    INSERT INTO tbl_erp_durus (tarih, vardiya, makine_kodu, neden, kategori, sure_dk, aciklama)
                    VALUES
                    (:d, '2. Vardiya', 'CNC-01', 'Spindle Rulman Aşınması', 'Arıza (Mekanik)', 75.0, 'Acil rulman değişimi yapıldı'),
                    (:d, '2. Vardiya', 'ENJ-01', 'Hammadde Besleme Tıkanıklığı', 'Hammadde / Besleme', 35.0, 'Bunker temizlendi'),
                    (:d, '1. Vardiya', 'ENJ-02', 'Kalıp Isıtıcı Rezistans Arızası', 'Arıza (Elektrik)', 25.0, 'Rezistans kablosu yenilendi');
                """), {"d": d_str})

                # Sipariş verisi ekle
                conn.execute(text("""
                    INSERT INTO tbl_erp_siparis (siparis_no, musteri_adi, urun_kodu, miktar, sevk_tarihi, sevk_miktari, durum)
                    VALUES
                    ('SIP-2026-089', 'Ford Otosan', 'PR-101', 2500, :d, 2500, 'Tamamlandı'),
                    ('SIP-2026-092', 'Bosch Sanayi', 'PR-303', 450, :d, 350, 'Kısmi Sevk'),
                    ('SIP-2026-095', 'Arçelik A.Ş.', 'PR-202', 1200, :d, 1200, 'Tamamlandı');
                """), {"d": d_str})
                conn.commit()
            finally:
                conn.execute(text("PRAGMA query_only = ON"))

    def inspect(self) -> Dict[str, Any]:
        return {
            "erp_type": "DEMO_SIMULATOR",
            "description": "Yerel Test ve Demo ERP Simülatörü",
            **self.inspect_views()
        }
