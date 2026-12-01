"""
Sabah Brifingi AI — ERP Tabanlı Veri Adaptörü Temel Sınıfı (Fail-Closed Read-Only)
Kurumsal ERP sistemlerine %100 Salt Okunur (Read-Only) erişim sağlar:
- Bağlantı seviyesinde salt okunur mod fail-closed olarak zorunlu kılınır.
- SQLite dosya bağlantıları gerçek URI `mode=ro` ile açılır ve `PRAGMA query_only = ON` doğrulanır.
- Salt okunur mod etkinleştirilemezse bağlantı derhal kapatılır ve reddedilir.
- Yalnızca izinli raporlama View'larına parametreli sorgular çalıştırılabilir;
  yetkisiz tablo erişimi reddedilir.
"""
import os
import sqlite3
import logging
import urllib.parse
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, Any, List, Optional, Iterable, Set
from datetime import date
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool

from backend.app.adapters.base import BaseDataSourceAdapter
from backend.app.adapters.erp.security import (
    validate_read_only_query,
    validate_view_identifier,
    validate_query_targets_allowed_views,
    enforce_connection_read_only,
    mask_connection_string,
    ErpSecurityViolation
)

logger = logging.getLogger("sabahbrifingi.erp.audit")


class BaseErpAdapter(BaseDataSourceAdapter):
    """
    Tüm ERP ve SQL Görünümü (View) adaptörleri için fail-closed salt okunur soyut temel sınıf.
    """
    def __init__(
        self,
        connection_string: str,
        production_view: str = "vw_SabahBrifingi_Uretim",
        downtime_view: str = "vw_SabahBrifingi_Duruslar",
        orders_view: str = "vw_SabahBrifingi_Siparisler",
        pool_timeout: int = 15,
        read_only_enforced: bool = True,
        allowed_views: Optional[Iterable[str]] = None
    ):
        if not read_only_enforced:
            raise ErpSecurityViolation(
                "Güvenlik İhlali: ERP adaptöründe salt okunur (read-only) koruma devre dışı bırakılamaz!"
            )

        self.connection_string = connection_string
        allowed_list = list(allowed_views) if allowed_views is not None else None

        # SQL Injection ve izinli görünüm kontrolü
        self.production_view = validate_view_identifier(production_view, allowed_views=allowed_list)
        self.downtime_view = validate_view_identifier(downtime_view, allowed_views=allowed_list)
        self.orders_view = validate_view_identifier(orders_view, allowed_views=allowed_list)

        self.allowed_views: Set[str] = (
            set(allowed_list) if allowed_list is not None
            else {self.production_view, self.downtime_view, self.orders_view}
        )
        self.pool_timeout = pool_timeout
        self.read_only_enforced = True
        self._engine: Optional[Engine] = None

    def _is_file_sqlite(self) -> bool:
        return (
            self.connection_string.lower().startswith("sqlite:///")
            and ":memory:" not in self.connection_string.lower()
        )

    @property
    def engine(self) -> Engine:
        if self._engine is None:
            engine_kwargs: Dict[str, Any] = {"echo": False}
            if self.connection_string.lower().startswith("sqlite"):
                if self._is_file_sqlite():
                    # Gerçek dosya tabanlı SQLite için sürücü seviyesinde URI mode=ro kullan
                    raw_path = urllib.parse.unquote(
                        self.connection_string[len("sqlite:///"):].split("?")[0]
                    )
                    abs_path = Path(raw_path).resolve()
                    uri_path = abs_path.as_posix()
                    ro_uri = f"file:{uri_path}?mode=ro"
                    timeout_val = self.pool_timeout

                    def _ro_sqlite_creator():
                        return sqlite3.connect(
                            ro_uri,
                            uri=True,
                            check_same_thread=False,
                            timeout=timeout_val
                        )

                    self._engine = create_engine("sqlite://", creator=_ro_sqlite_creator, echo=False)
                else:
                    engine_kwargs["connect_args"] = {
                        "check_same_thread": False,
                        "timeout": self.pool_timeout
                    }
                    if ":memory:" in self.connection_string:
                        engine_kwargs["poolclass"] = StaticPool
                    self._engine = create_engine(self.connection_string, **engine_kwargs)
            else:
                engine_kwargs["pool_timeout"] = self.pool_timeout
                engine_kwargs["pool_size"] = 5
                engine_kwargs["max_overflow"] = 2
                engine_kwargs["pool_pre_ping"] = True
                self._engine = create_engine(self.connection_string, **engine_kwargs)
        return self._engine

    @contextmanager
    def get_read_only_connection(self):
        """
        ERP veritabanına fail-closed salt okunur ve zaman aşımı korumalı bağlantı açar.
        Salt okunur mod etkinleştirilemez veya doğrulanamazsa bağlantı derhal kapatılır,
        güvenlik hatası loglanır ve ErpSecurityViolation fırlatılır.
        """
        conn = self.engine.connect()
        try:
            enforce_connection_read_only(conn, self.engine.dialect.name)
        except Exception as exc:
            logger.error(
                "ERP Salt Okunur Bağlantı Reddedildi (Fail-Closed). Kaynak: %s | Hata: %s",
                mask_connection_string(self.connection_string),
                str(exc)
            )
            try:
                conn.close()
            except Exception:
                pass
            if isinstance(exc, ErpSecurityViolation):
                raise
            raise ErpSecurityViolation(
                f"Güvenlik İhlali: Salt okunur mod kurulamadığı için bağlantı kapatıldı: {exc}"
            ) from exc

        try:
            conn_with_opts = conn.execution_options(timeout=self.pool_timeout)
            yield conn_with_opts
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def _verify_target_is_authorized_view(self, conn, view_name: str) -> None:
        """
        Hedef nesnenin izinli listeye dahil gerçek bir raporlama View'ı olduğunu doğrular.
        Ham/yetkisiz tabloların View yerine okunmasını engeller.
        """
        validate_view_identifier(view_name, allowed_views=self.allowed_views)

        dialect = self.engine.dialect.name.lower()
        if "sqlite" in dialect:
            obj_type = conn.execute(
                text("SELECT type FROM sqlite_master WHERE name = :vname"),
                {"vname": view_name}
            ).scalar()
            if obj_type is not None and str(obj_type).lower() != "view":
                logger.error(
                    "ERP Güvenlik İhlali: '%s' bir View değil ('%s'). Ham tablo erişimi reddedildi.",
                    view_name, obj_type
                )
                raise ErpSecurityViolation(
                    f"Güvenlik İhlali: Yetkisiz tablo erişimi reddedildi ('{view_name}' bir View değil: '{obj_type}'). "
                    f"SabahBrifingiAI yalnızca onaylı raporlama View'larını okuyabilir."
                )

    def execute_read_only_query(
        self,
        query_str: str,
        params: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Yalnızca izinli ERP raporlama View'larını hedefleyen parametreli salt okunur SELECT sorgusu çalıştırır.
        """
        validate_read_only_query(query_str)
        validate_query_targets_allowed_views(query_str, self.allowed_views)

        with self.get_read_only_connection() as conn:
            rows = conn.execute(text(query_str), params or {}).mappings().all()
            results = [dict(r) for r in rows]
            logger.info(
                "ERP Salt Okunur Sorgu Çalıştırıldı: satır=%d, kaynak=%s",
                len(results),
                mask_connection_string(self.connection_string)
            )
            return results

    def test_connection(self) -> Dict[str, Any]:
        """ERP veritabanı bağlantısını ve salt okunur sorgu yetkisini test eder."""
        try:
            with self.get_read_only_connection() as conn:
                conn.execute(text("SELECT 1 AS is_alive")).scalar()
                logger.info(
                    "ERP Bağlantı testi başarılı (Salt Okunur). Kaynak: %s",
                    mask_connection_string(self.connection_string)
                )
                return {
                    "success": True,
                    "message": "ERP veritabanına başarıyla bağlanıldı (Salt Okunur Doğrulandı).",
                    "code": 200
                }
        except ErpSecurityViolation as se:
            logger.error(
                "ERP Güvenlik İhlali (Bağlantı Reddedildi): %s. Kaynak: %s",
                str(se),
                mask_connection_string(self.connection_string)
            )
            return {
                "success": False,
                "message": str(se),
                "code": 403
            }
        except Exception as e:
            logger.warning(
                "ERP Bağlantı testi başarısız: %s. Kaynak: %s",
                str(e),
                mask_connection_string(self.connection_string)
            )
            return {
                "success": False,
                "message": f"ERP bağlantı hatası: {str(e)}",
                "code": 500
            }

    def inspect_views(self) -> Dict[str, Any]:
        """Tasarımı yapılan 3 temel SQL view'ının veritabanında mevcut ve yetkili View olduğunu denetler."""
        views_status = {}
        for view_name in [self.production_view, self.downtime_view, self.orders_view]:
            query_str = f"SELECT * FROM {view_name} WHERE 1=0"
            try:
                validate_read_only_query(query_str)
                validate_query_targets_allowed_views(query_str, self.allowed_views)
                with self.get_read_only_connection() as conn:
                    self._verify_target_is_authorized_view(conn, view_name)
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
        """Üretim verilerini salt okunur olarak çeker."""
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
        validate_query_targets_allowed_views(query_str, self.allowed_views)
        with self.get_read_only_connection() as conn:
            self._verify_target_is_authorized_view(conn, self.production_view)
            rows = conn.execute(text(query_str), {"target_date": target_date.strftime("%Y-%m-%d")}).mappings().all()
            results = [dict(r) for r in rows]
            logger.info(
                "ERP Üretim verisi okundu: view=%s, tarih=%s, kayıt_sayısı=%d, hedef=%s",
                self.production_view,
                target_date.strftime("%Y-%m-%d"),
                len(results),
                mask_connection_string(self.connection_string)
            )
            return results

    def extract_downtime_view(self, target_date: date) -> List[Dict[str, Any]]:
        """Duruş verilerini salt okunur olarak çeker."""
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
        validate_query_targets_allowed_views(query_str, self.allowed_views)
        with self.get_read_only_connection() as conn:
            self._verify_target_is_authorized_view(conn, self.downtime_view)
            rows = conn.execute(text(query_str), {"target_date": target_date.strftime("%Y-%m-%d")}).mappings().all()
            results = [dict(r) for r in rows]
            logger.info(
                "ERP Duruş verisi okundu: view=%s, tarih=%s, kayıt_sayısı=%d, hedef=%s",
                self.downtime_view,
                target_date.strftime("%Y-%m-%d"),
                len(results),
                mask_connection_string(self.connection_string)
            )
            return results

    def extract_orders_view(self, target_date: date) -> List[Dict[str, Any]]:
        """Sipariş ve sevkiyat verilerini salt okunur olarak çeker."""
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
        validate_query_targets_allowed_views(query_str, self.allowed_views)
        with self.get_read_only_connection() as conn:
            self._verify_target_is_authorized_view(conn, self.orders_view)
            rows = conn.execute(text(query_str)).mappings().all()
            results = [dict(r) for r in rows]
            logger.info(
                "ERP Sipariş verisi okundu: view=%s, kayıt_sayısı=%d, hedef=%s",
                self.orders_view,
                len(results),
                mask_connection_string(self.connection_string)
            )
            return results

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
