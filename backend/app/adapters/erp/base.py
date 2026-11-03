"""
Sabah Brifingi AI — ERP Tabanlı Veri Adaptörü Temel Sınıfı
"""
from abc import abstractmethod
from typing import Dict, Any, List, Optional
from datetime import date
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from backend.app.adapters.base import BaseDataSourceAdapter
from backend.app.adapters.erp.security import validate_read_only_query, ErpSecurityViolation


class BaseErpAdapter(BaseDataSourceAdapter):
    """
    Tüm ERP ve SQL Görünümü (View) adaptörleri için soyut temel sınıf.
    """
    def __init__(
        self,
        connection_string: str,
        production_view: str = "vw_SabahBrifingi_Uretim",
        downtime_view: str = "vw_SabahBrifingi_Duruslar",
        orders_view: str = "vw_SabahBrifingi_Siparisler",
        pool_timeout: int = 15
    ):
        self.connection_string = connection_string
        self.production_view = production_view
        self.downtime_view = downtime_view
        self.orders_view = orders_view
        self.pool_timeout = pool_timeout
        self._engine: Optional[Engine] = None

    @property
    def engine(self) -> Engine:
        if self._engine is None:
            engine_kwargs: Dict[str, Any] = {"echo": False}
            if self.connection_string.startswith("sqlite"):
                from sqlalchemy.pool import StaticPool
                engine_kwargs["connect_args"] = {"check_same_thread": False}
                if ":memory:" in self.connection_string:
                    engine_kwargs["poolclass"] = StaticPool
            else:
                engine_kwargs["pool_timeout"] = self.pool_timeout
                engine_kwargs["pool_pre_ping"] = True
            self._engine = create_engine(self.connection_string, **engine_kwargs)
        return self._engine

    def test_connection(self) -> Dict[str, Any]:
        """ERP veritabanı bağlantısını ve temel sorgu yetkisini test eder."""
        try:
            with self.engine.connect() as conn:
                res = conn.execute(text("SELECT 1 AS is_alive")).scalar()
                return {
                    "success": True,
                    "message": "ERP veritabanına başarıyla bağlanıldı (Salt Okunur).",
                    "code": 200
                }
        except Exception as e:
            return {
                "success": False,
                "message": f"ERP bağlantı hatası: {str(e)}",
                "code": 500
            }

    def inspect_views(self) -> Dict[str, Any]:
        """Tasarımı yapılan 3 temel SQL view'ının veritabanında mevcut olup olmadığını denetler."""
        views_status = {}
        for view_name in [self.production_view, self.downtime_view, self.orders_view]:
            query_str = f"SELECT * FROM {view_name} WHERE 1=0"
            try:
                validate_read_only_query(query_str)
                with self.engine.connect() as conn:
                    result = conn.execute(text(query_str))
                    columns = list(result.keys())
                    views_status[view_name] = {
                        "available": True,
                        "columns": columns
                    }
            except Exception as e:
                views_status[view_name] = {
                    "available": False,
                    "error": str(e)
                }

        all_ok = all(v.get("available") for v in views_status.values())
        return {
            "all_views_ready": all_ok,
            "views": views_status
        }

    def inspect(self) -> Dict[str, Any]:
        """BaseDataSourceAdapter arayüzü uyumluluğu için."""
        return {
            "source_type": "ERP_SQL_VIEW",
            **self.inspect_views()
        }

    def extract_and_normalize(self, column_mappings: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """BaseDataSourceAdapter arayüzü uyumluluğu için."""
        return self.extract_all(date.today())

    def extract_production_view(self, target_date: date) -> List[Dict[str, Any]]:
        """Üretim verilerini çeker."""
        query_str = f"""
            SELECT 
                Tarih AS record_date,
                Vardiya AS shift,
                MakineKodu AS machine_code,
                UrunKodu AS product_code,
                UrunAdi AS product_name,
                PlanlananAdet AS planned_qty,
                GerceklesenAdet AS actual_qty,
                FireAdedi AS scrap_qty,
                OperatorAdi AS operator_name
            FROM {self.production_view}
            WHERE Tarih = :target_date
        """
        validate_read_only_query(query_str)
        with self.engine.connect() as conn:
            rows = conn.execute(text(query_str), {"target_date": target_date.strftime("%Y-%m-%d")}).mappings().all()
            return [dict(r) for r in rows]

    def extract_downtime_view(self, target_date: date) -> List[Dict[str, Any]]:
        """Duruş verilerini çeker."""
        query_str = f"""
            SELECT 
                Tarih AS record_date,
                Vardiya AS shift,
                MakineKodu AS machine_code,
                DurusNedeni AS reason,
                DurusKategorisi AS category,
                SureDk AS duration_minutes,
                Aciklama AS notes
            FROM {self.downtime_view}
            WHERE Tarih = :target_date
        """
        validate_read_only_query(query_str)
        with self.engine.connect() as conn:
            rows = conn.execute(text(query_str), {"target_date": target_date.strftime("%Y-%m-%d")}).mappings().all()
            return [dict(r) for r in rows]

    def extract_orders_view(self, target_date: date) -> List[Dict[str, Any]]:
        """Sipariş ve sevkiyat verilerini çeker."""
        query_str = f"""
            SELECT 
                SiparisNo AS order_number,
                MusteriAdi AS customer_name,
                UrunKodu AS product_code,
                Miktar AS order_qty,
                SevkTarihi AS promised_date,
                SevkMiktari AS delivered_qty,
                Durum AS status
            FROM {self.orders_view}
        """
        validate_read_only_query(query_str)
        with self.engine.connect() as conn:
            rows = conn.execute(text(query_str)).mappings().all()
            return [dict(r) for r in rows]

    def extract_all(self, target_date: date) -> Dict[str, Any]:
        """Tüm ERP görünümlerinden hedef gün verilerini toplayıp standardize eder."""
        production = self.extract_production_view(target_date)
        downtimes = self.extract_downtime_view(target_date)
        orders = self.extract_orders_view(target_date)
        
        return {
            "source_type": "ERP_SQL_VIEW",
            "date": target_date.strftime("%Y-%m-%d"),
            "production_count": len(production),
            "downtime_count": len(downtimes),
            "order_count": len(orders),
            "production_records": production,
            "downtime_records": downtimes,
            "order_records": orders
        }
