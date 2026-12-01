"""
SabahBrifingiAI — Test Veritabanı Güvenlik ve İzolasyon Modülü (Test Database Guard)

Gerçek müşteri, üretim ve geliştirme veritabanlarının kazara test verileriyle bozulmasını,
üzerine yazılmasını veya silinmesini kesin (fail-closed) olarak engelleyen güvenlik katmanı.

Temel İlkeler:
1. Varsayılan test veritabanı daima `SQLite :memory:` olarak izole oluşturulur.
2. Uygulamanın genel `engine` ve `SessionLocal` nesneleri asla kullanılmaz.
3. Fiziksel test veritabanı yalnızca açıkça belirlenmiş `ISOLATED_TEST_DB_DIR` altında,
   benzersiz dosya adıyla, sembolik bağlantı (symlink) olmadan ve mevcut dosyanın üzerine
   yazmadan oluşturulabilir.
4. `SABAH_ENV=test` uygulama kodu tarafından otomatik olarak ayarlanmaz; çalışma ortamı
   ve veritabanı bağlantısı birlikte doğrulanır.
5. Sabit test tenant kimliklerinin yeniden kullanımı engellenir; her çalıştırma için
   benzersiz `TEST-RUN-<8hex>-<ROLE>` kiracı kimlikleri üretilir ve temizleme işlemleri
   yalnızca o çalıştırmaya ait test kiracılarıyla sınırlandırılır.
"""

import os
import re
import uuid
import shutil
import urllib.parse
from pathlib import Path
from datetime import datetime
from typing import Optional, Tuple, Union, Dict, Iterable, Set
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent


class SecurityViolationError(PermissionError):
    """Güvenlik denetimi başarısız olduğunda fırlatılan kritik güvenlik istisnası."""
    pass


class TestDatabaseGuard:
    """
    Test ortamı ve veritabanı güvenliğini denetleyen fail-closed merkezi bekçi.
    Üretim, geliştirme, mevcut müşteri veya izole test dizini dışındaki tüm
    veritabanı bağlantılarını kesin olarak reddeder.
    """

    # Fiziksel test veritabanları için tek yetkili izole dizin
    ISOLATED_TEST_DB_DIR = (ROOT_DIR / "data" / "test_data" / "isolated_dbs").resolve()
    PRODUCTION_STORAGE_DIR = (ROOT_DIR / "data" / "storage").resolve()

    # Çalıştırma bazlı benzersiz test tenant kimlik kalıbı
    TEST_TENANT_PATTERN = re.compile(r"^TEST-RUN-[0-9a-f]{8}-(MFG|RET|OTHER)$")
    SAFE_DB_FILENAME_PATTERN = re.compile(r"^[A-Za-z0-9_-]{3,120}\.db$")

    # Üretim / geliştirme / müşteri veritabanı göstergeleri (istisnasız yasak)
    FORBIDDEN_PROD_DEV_PATTERNS = [
        re.compile(r"sabah_brifingi", re.IGNORECASE),
        re.compile(r"production", re.IGNORECASE),
        re.compile(r"(?:^|[/\\._-])prod(?:[/\\._-]|$)", re.IGNORECASE),
        re.compile(r"development", re.IGNORECASE),
        re.compile(r"(?:^|[/\\._-])dev(?:[/\\._-]|$)", re.IGNORECASE),
        re.compile(r"(?:^|[/\\._-])live(?:[/\\._-]|$)", re.IGNORECASE),
        re.compile(r"musteri", re.IGNORECASE),
        re.compile(r"gercek", re.IGNORECASE),
        re.compile(r"customer", re.IGNORECASE),
        re.compile(r"client", re.IGNORECASE),
        re.compile(r"staging", re.IGNORECASE),
    ]

    NON_TEST_ENV_VALUES = {"production", "prod", "development", "dev", "staging", "live"}

    @classmethod
    def get_url_from_target(cls, url_or_engine: Union[str, Engine]) -> str:
        """Engine veya str nesnesinden normalize edilmiş veritabanı URL'sini alır."""
        if isinstance(url_or_engine, Engine):
            raw = str(url_or_engine.url)
        else:
            raw = str(url_or_engine).strip()
        return urllib.parse.unquote(raw)

    @classmethod
    def _verify_test_environment(cls, env_name: Optional[str] = None) -> None:
        """
        Çalışma ortamının açıkça TEST ortamı olduğunu fail-closed doğrular.
        Ortam değişkenlerini asla otomatik olarak değiştirmez.
        """
        sabah_env = (os.getenv("SABAH_ENV") or "").strip().lower()
        generic_env = (os.getenv("ENVIRONMENT") or "").strip().lower()
        is_pytest = os.getenv("PYTEST_CURRENT_TEST") is not None

        # Açıkça üretim/geliştirme/canlı ortamı set edilmişse pytest içinde bile REDDET
        if sabah_env in cls.NON_TEST_ENV_VALUES or generic_env in cls.NON_TEST_ENV_VALUES:
            raise SecurityViolationError(
                f"GÜVENLİK İHLALİ: Üretim veya geliştirme ortamında test veritabanı işlemi yasaktır! "
                f"(SABAH_ENV='{sabah_env}', ENVIRONMENT='{generic_env}')"
            )

        if env_name is not None:
            normalized = env_name.strip().lower()
            if normalized != "test":
                raise SecurityViolationError(
                    f"GÜVENLİK İHLALİ: Test işlemi yalnızca 'test' ortamında çalışabilir. "
                    f"Belirtilen ortam: '{normalized or 'TANIMSIZ'}'"
                )
            return

        active_env = sabah_env or generic_env
        if active_env != "test" and not is_pytest:
            raise SecurityViolationError(
                f"GÜVENLİK İHLALİ: Test veri üretimi yalnızca açıkça tanımlanmış TEST ortamında çalışabilir. "
                f"Aktif Ortam: '{active_env or 'TANIMSIZ'}'. "
                f"Lütfen ortamı 'SABAH_ENV=test' olarak ayarlayınız."
            )

    @classmethod
    def _get_app_live_db_path(cls) -> Optional[Path]:
        """Uygulamanın yapılandırılmış canlı/varsayılan veritabanı dosya yolunu döndürür."""
        try:
            from backend.app.core.config import settings
            app_url = urllib.parse.unquote(str(settings.DATABASE_URL or "")).strip()
            if app_url.startswith("sqlite:///"):
                raw = app_url.replace("sqlite:///", "", 1).split("?")[0]
                if raw and raw != ":memory:":
                    return Path(os.path.realpath(raw))
        except Exception:
            pass
        return Path(os.path.realpath(str(cls.PRODUCTION_STORAGE_DIR / "sabah_brifingi.db")))

    @classmethod
    def _assert_no_symlink_in_hierarchy(cls, candidate: Path) -> None:
        """
        Hedef dosyanın kendisinde veya üst dizin zincirinde herhangi bir sembolik bağlantı
        (symlink / junction) bulunmadığını doğrular.
        """
        current = candidate
        checked: Set[str] = set()
        while True:
            key = str(current)
            if key in checked:
                break
            checked.add(key)
            if os.path.islink(key) or current.is_symlink():
                raise SecurityViolationError(
                    f"GÜVENLİK İHLALİ: Sembolik bağlantı (symlink) ile test alanı dışına çıkış tespit edildi: '{current}'"
                )
            # Windows reparse point / junction kontrolü (Python 3.12+ is_junction varsa)
            is_junction_fn = getattr(current, "is_junction", None)
            if callable(is_junction_fn) and is_junction_fn():
                raise SecurityViolationError(
                    f"GÜVENLİK İHLALİ: Dizin bağlantısı (junction) tespit edildi ve reddedildi: '{current}'"
                )
            parent = current.parent
            if parent == current:
                break
            current = parent

    @classmethod
    def _resolve_and_verify_physical_db_path(
        cls,
        raw_path: str,
        allow_existing: bool = False
    ) -> Path:
        """
        Fiziksel SQLite test veritabanı yolunu gerçek yoluna dönüştürür ve doğrular:
        - Path traversal ('..') engellenir.
        - Sembolik bağlantılar (symlink) engellenir.
        - Yol mutlaka ISOLATED_TEST_DB_DIR içinde olmalıdır.
        - Üretim depolama dizini ve mevcut müşteri DB dosyası engellenir.
        - allow_existing=False ise mevcut dosyanın üzerine yazma kesin olarak reddedilir.
        """
        cleaned = (raw_path or "").strip()
        if not cleaned:
            raise SecurityViolationError("GÜVENLİK İHLALİ: Fiziksel test veritabanı dosya yolu boş olamaz.")

        # Path traversal engeli
        path_parts = re.split(r"[/\\]", cleaned)
        if ".." in path_parts:
            raise SecurityViolationError(
                f"GÜVENLİK İHLALİ: Veritabanı yolunda üst dizine geçiş ('..') yasaktır: '{cleaned}'"
            )

        candidate = Path(cleaned)
        if not candidate.is_absolute():
            candidate = ROOT_DIR / candidate

        # Sembolik bağlantı denetimi (realpath öncesinde!)
        cls._assert_no_symlink_in_hierarchy(candidate)

        # İzole test dizininin de symlink olmadığını doğrula
        cls.ISOLATED_TEST_DB_DIR.mkdir(parents=True, exist_ok=True)
        cls._assert_no_symlink_in_hierarchy(cls.ISOLATED_TEST_DB_DIR)

        real_path = Path(os.path.realpath(str(candidate)))
        isolated_root = Path(os.path.realpath(str(cls.ISOLATED_TEST_DB_DIR)))
        prod_storage = Path(os.path.realpath(str(cls.PRODUCTION_STORAGE_DIR)))

        # Yasaklı üretim/geliştirme isim kalıpları (istisnasız reddet)
        for pattern in cls.FORBIDDEN_PROD_DEV_PATTERNS:
            if pattern.search(real_path.name) or pattern.search(cleaned):
                raise SecurityViolationError(
                    f"GÜVENLİK İHLALİ: Üretim, geliştirme veya müşteri veritabanı kalıbı tespit edildi: '{cleaned}'"
                )

        # Canlı/uygulama DB dosyasına veya data/storage dizinine erişim kesin yasak
        app_live_db = cls._get_app_live_db_path()
        if app_live_db and real_path == app_live_db:
            raise SecurityViolationError(
                f"GÜVENLİK İHLALİ: Uygulamanın canlı veritabanı dosyası hedeflenemez: '{real_path}'"
            )
        if real_path == prod_storage or real_path.is_relative_to(prod_storage):
            raise SecurityViolationError(
                f"GÜVENLİK İHLALİ: Üretim depolama dizini ('data/storage') altında test DB oluşturulamaz: '{real_path}'"
            )

        # Yalnızca ISOLATED_TEST_DB_DIR altında olmalıdır
        if not real_path.is_relative_to(isolated_root) or real_path == isolated_root:
            raise SecurityViolationError(
                f"GÜVENLİK İHLALİ: Fiziksel test veritabanı yalnızca izole test dizini içinde olabilir.\n"
                f"İzinli Dizin: {isolated_root}\n"
                f"Reddedilen Yol: {real_path}"
            )

        # Dosya adı biçim doğrulaması
        if not cls.SAFE_DB_FILENAME_PATTERN.match(real_path.name):
            raise SecurityViolationError(
                f"GÜVENLİK İHLALİ: Geçersiz test veritabanı dosya adı: '{real_path.name}'. "
                f"Dosya yalnızca harf, rakam, '_' ve '-' içermeli ve '.db' ile bitmelidir."
            )

        # Mevcut dosyanın üzerine yazma engeli
        if not allow_existing and (candidate.exists() or real_path.exists()):
            raise SecurityViolationError(
                f"GÜVENLİK İHLALİ: Mevcut veritabanı dosyasının üzerine yazılması yasaktır: '{real_path}'. "
                f"Lütfen yeni ve benzersiz bir test veritabanı dosya adı kullanınız."
            )

        return real_path

    @classmethod
    def validate_test_database(
        cls,
        url_or_engine: Union[str, Engine],
        env_name: Optional[str] = None,
        allow_existing: bool = False
    ) -> bool:
        """
        Veritabanı URL'sini ve çalışma ortamını fail-closed katı kurallara göre doğrular.
        Uygunsuzluk halinde SecurityViolationError fırlatır.
        """
        # 1. Çalışma Ortamı Doğrulaması
        cls._verify_test_environment(env_name=env_name)

        # 2. Veritabanı URL Çözümleme
        db_url = cls.get_url_from_target(url_or_engine)
        if not db_url:
            raise SecurityViolationError("GÜVENLİK İHLALİ: Veritabanı URL'si boş veya tanımsız!")

        # 3. Uygulamanın global engine'i ile aynı nesne olmamalı
        if isinstance(url_or_engine, Engine):
            try:
                from backend.app.models.base import engine as app_engine
                if url_or_engine is app_engine:
                    raise SecurityViolationError(
                        "GÜVENLİK İHLALİ: Uygulamanın genel veritabanı motoru (app engine) testlerde kullanılamaz!"
                    )
            except ImportError:
                pass

        # 4. In-Memory SQLite (Varsayılan ve en güvenli mod)
        if db_url in ("sqlite:///:memory:", "sqlite://"):
            return True

        # 5. Yasaklı Üretim ve Geliştirme Kalıpları Kontrolü (Tüm diyalektler için)
        for pattern in cls.FORBIDDEN_PROD_DEV_PATTERNS:
            if pattern.search(db_url):
                raise SecurityViolationError(
                    f"GÜVENLİK İHLALİ: Üretim veya geliştirme veritabanı bağlantısı tespit edildi! "
                    f"Hedef URL: '{db_url}'"
                )

        # 6. SQLite Dışındaki Harici Veritabanı URL'lerini Reddet
        if not db_url.lower().startswith("sqlite:///"):
            raise SecurityViolationError(
                f"GÜVENLİK İHLALİ: Yalnızca izole SQLite ':memory:' veya yetkili test dizinindeki "
                f"SQLite test dosyalarına izin verilir. Reddedilen URL: '{db_url}'"
            )

        # 7. Fiziksel SQLite Dosya Yolunu Gerçek Yoluyla Doğrula
        raw_file_path = db_url[len("sqlite:///"):].split("?")[0]
        if raw_file_path == ":memory:":
            return True

        cls._resolve_and_verify_physical_db_path(raw_file_path, allow_existing=allow_existing)
        return True

    @classmethod
    def generate_unique_test_db_path(cls, prefix: str = "sb_isolated_test") -> Path:
        """İzole test dizini altında benzersiz, çakışmasız yeni bir test DB dosya yolu üretir."""
        cls.ISOLATED_TEST_DB_DIR.mkdir(parents=True, exist_ok=True)
        cls._assert_no_symlink_in_hierarchy(cls.ISOLATED_TEST_DB_DIR)
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        unique_hex = uuid.uuid4().hex[:8]
        return cls.ISOLATED_TEST_DB_DIR / f"{prefix}_{timestamp}_{unique_hex}.db"

    @classmethod
    def generate_run_tenant_ids(cls, run_id: Optional[str] = None) -> Dict[str, str]:
        """
        Her test çalıştırması için benzersiz test kiracı (tenant) kimlikleri üretir.
        Sabit tenant kimliklerinin yeniden kullanımını engeller.
        """
        if run_id is not None:
            rid = str(run_id).strip().lower()
            if not re.match(r"^[0-9a-f]{8}$", rid):
                raise SecurityViolationError(
                    f"GÜVENLİK İHLALİ: Geçersiz test run_id formatı: '{run_id}'. 8 karakterli hex olmalıdır."
                )
        else:
            rid = uuid.uuid4().hex[:8]

        return {
            "run_id": rid,
            "mfg": f"TEST-RUN-{rid}-MFG",
            "ret": f"TEST-RUN-{rid}-RET",
            "other": f"TEST-RUN-{rid}-OTHER",
        }

    @classmethod
    def assert_tenant_is_test(
        cls,
        tenant_id: str,
        allowed_run_tenants: Optional[Iterable[str]] = None
    ) -> None:
        """
        İşlem yapılmak istenen tenant kimliğinin geçerli, benzersiz bir test çalıştırmasına ait
        olduğunu doğrular. Gerçek müşteri kimliği veya farklı bir çalıştırmaya ait tenant verilirse reddeder.
        """
        tid = (tenant_id or "").strip()
        if not cls.TEST_TENANT_PATTERN.match(tid):
            raise SecurityViolationError(
                f"GÜVENLİK İHLALİ: Gerçek müşteri veya geçersiz tenant kimliği ('{tid}') "
                f"üzerinde test silme/yazma işlemi ENGELLENDİ!"
            )

        if allowed_run_tenants is not None:
            allowed_set = set(allowed_run_tenants)
            if tid not in allowed_set:
                raise SecurityViolationError(
                    f"GÜVENLİK İHLALİ: Yanlış veya başka bir çalıştırmaya ait tenant ('{tid}') "
                    f"üzerinde silme/değiştirme işlemi ENGELLENDİ! İzin verilenler: {sorted(allowed_set)}"
                )

    @classmethod
    def assert_tenants_do_not_exist(
        cls,
        db: Session,
        mfg_tenant_id: str,
        retail_tenant_ids: Iterable[str]
    ) -> None:
        """
        Hedeflenen test tenant kimliklerinden herhangi biri veritabanında zaten mevcutsa
        çakışmayı ve veri silinmesini önlemek için işlemi güvenli şekilde reddeder.
        """
        from backend.app.models.production import Tenant as MfgTenant
        from backend.app.models.retail import RetailTenant

        cls.assert_tenant_is_test(mfg_tenant_id)
        if db.query(MfgTenant).filter(MfgTenant.id == mfg_tenant_id).first() is not None:
            raise SecurityViolationError(
                f"GÜVENLİK İHLALİ: Aynı test tenant kimliği ('{mfg_tenant_id}') veritabanında zaten mevcut! "
                f"Mevcut verilerin üzerine yazılmaması için işlem reddedildi."
            )

        for rtid in retail_tenant_ids:
            cls.assert_tenant_is_test(rtid)
            if db.query(RetailTenant).filter(RetailTenant.id == rtid).first() is not None:
                raise SecurityViolationError(
                    f"GÜVENLİK İHLALİ: Aynı test tenant kimliği ('{rtid}') veritabanında zaten mevcut! "
                    f"Mevcut verilerin üzerine yazılmaması için işlem reddedildi."
                )

    @classmethod
    def cleanup_test_run_data(
        cls,
        db: Session,
        target_engine: Engine,
        tenant_ids_to_delete: Iterable[str],
        allowed_run_tenants: Iterable[str],
        env_name: Optional[str] = None
    ) -> int:
        """
        Yalnızca doğrulanmış test veritabanında ve yalnızca aktif çalıştırmaya ait
        onaylı test kiracılarının kayıtlarını güvenli şekilde temizler.
        Yanlış veya gerçek müşteri tenant'ı verilirse tek satır silmeden reddeder.
        """
        # 1. Veritabanı ve ortam güvenliğini doğrula
        cls.validate_test_database(target_engine, env_name=env_name, allow_existing=True)

        # 2. Session gerçekten bu izole test engine'ine mi bağlı?
        if db.get_bind() is not target_engine:
            raise SecurityViolationError(
                "GÜVENLİK İHLALİ: Oturum (Session), doğrulanan test motoruna bağlı değil!"
            )

        targets = list(tenant_ids_to_delete)
        allowed = set(allowed_run_tenants)
        if not targets:
            return 0

        # 3. Silmeden önce TÜM hedef kiracıları doğrula (fail-closed)
        for tid in targets:
            cls.assert_tenant_is_test(tid, allowed_run_tenants=allowed)

        from backend.app.models.retail import (
            RetailTenant, Branch, ProductCategory, Product, ProductBatch,
            InventoryMovement, SalesTransaction, SalesItem, SalesItemBatchAllocation,
            SpoilageRecord, CuttingAndPrepLog, StockTransfer, StockTransferItem,
            RetailUser, ProcessedEvent
        )
        from backend.app.models.production import (
            Tenant as MfgTenant, UploadBatch, ProductionRecord, DowntimeRecord, OrderRecord
        )

        deleted_rows = 0

        # Perakende kayıtlarını sil (sadece targets içindeki tenant_id'ler)
        tx_ids = [t[0] for t in db.query(SalesTransaction.id).filter(SalesTransaction.tenant_id.in_(targets)).all()]
        if tx_ids:
            item_ids = [i[0] for i in db.query(SalesItem.id).filter(SalesItem.transaction_id.in_(tx_ids)).all()]
            if item_ids:
                deleted_rows += db.query(SalesItemBatchAllocation).filter(
                    SalesItemBatchAllocation.sales_item_id.in_(item_ids)
                ).delete(synchronize_session=False)
            deleted_rows += db.query(SalesItem).filter(SalesItem.transaction_id.in_(tx_ids)).delete(synchronize_session=False)
            deleted_rows += db.query(SalesTransaction).filter(SalesTransaction.id.in_(tx_ids)).delete(synchronize_session=False)

        batch_ids = [b[0] for b in db.query(ProductBatch.id).filter(ProductBatch.tenant_id.in_(targets)).all()]
        if batch_ids:
            deleted_rows += db.query(SalesItemBatchAllocation).filter(
                SalesItemBatchAllocation.batch_id.in_(batch_ids)
            ).delete(synchronize_session=False)

        branch_ids = [b[0] for b in db.query(Branch.id).filter(Branch.tenant_id.in_(targets)).all()]
        if branch_ids:
            deleted_rows += db.query(ProcessedEvent).filter(
                ProcessedEvent.branch_id.in_(branch_ids)
            ).delete(synchronize_session=False)

        deleted_rows += db.query(SpoilageRecord).filter(SpoilageRecord.tenant_id.in_(targets)).delete(synchronize_session=False)
        deleted_rows += db.query(CuttingAndPrepLog).filter(CuttingAndPrepLog.tenant_id.in_(targets)).delete(synchronize_session=False)
        deleted_rows += db.query(InventoryMovement).filter(InventoryMovement.tenant_id.in_(targets)).delete(synchronize_session=False)
        deleted_rows += db.query(ProductBatch).filter(ProductBatch.tenant_id.in_(targets)).delete(synchronize_session=False)
        deleted_rows += db.query(Product).filter(Product.tenant_id.in_(targets)).delete(synchronize_session=False)
        deleted_rows += db.query(ProductCategory).filter(ProductCategory.tenant_id.in_(targets)).delete(synchronize_session=False)
        deleted_rows += db.query(RetailUser).filter(RetailUser.tenant_id.in_(targets)).delete(synchronize_session=False)
        deleted_rows += db.query(Branch).filter(Branch.tenant_id.in_(targets)).delete(synchronize_session=False)
        deleted_rows += db.query(RetailTenant).filter(RetailTenant.id.in_(targets)).delete(synchronize_session=False)

        # Üretim kayıtlarını sil (sadece targets içindeki tenant_id'ler)
        deleted_rows += db.query(DowntimeRecord).filter(DowntimeRecord.tenant_id.in_(targets)).delete(synchronize_session=False)
        deleted_rows += db.query(ProductionRecord).filter(ProductionRecord.tenant_id.in_(targets)).delete(synchronize_session=False)
        deleted_rows += db.query(OrderRecord).filter(OrderRecord.tenant_id.in_(targets)).delete(synchronize_session=False)
        deleted_rows += db.query(UploadBatch).filter(UploadBatch.tenant_id.in_(targets)).delete(synchronize_session=False)
        deleted_rows += db.query(MfgTenant).filter(MfgTenant.id.in_(targets)).delete(synchronize_session=False)

        db.commit()
        return deleted_rows

    @classmethod
    def backup_physical_test_db_if_exists(cls, url_or_path: Union[str, Path]) -> Optional[Path]:
        """
        İzole test dizinindeki mevcut bir fiziksel test dosyası varsa zaman damgalı kopyasını alır.
        İzole test dizini dışındaki dosyalara dokunmaz.
        """
        raw_path = str(url_or_path)
        if "sqlite:///" in raw_path:
            raw_path = raw_path.replace("sqlite:///", "", 1).split("?")[0]

        if ":memory:" in raw_path or not raw_path:
            return None

        p = cls._resolve_and_verify_physical_db_path(raw_path, allow_existing=True)
        if p.exists() and p.is_file() and p.stat().st_size > 0:
            backup_dir = cls.ISOLATED_TEST_DB_DIR / "backups"
            backup_dir.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            backup_file = backup_dir / f"{p.stem}_{timestamp}.bak"
            shutil.copy2(p, backup_file)
            return backup_file

        return None

    @classmethod
    def create_safe_test_engine(
        cls,
        db_path: Optional[str] = None,
        physical: bool = False,
        echo: bool = False,
        env_name: Optional[str] = None
    ) -> Tuple[Engine, sessionmaker]:
        """
        Yalnızca doğrulanmış ve güvenli bir test veritabanı motoru (Engine) ve
        oturum oluşturucu (TestSessionLocal) üretir.

        Varsayılan: SQLite `:memory:` (fiziksel dosya oluşturmaz).
        `SABAH_ENV=test` ortam değişkenini otomatik ayarlamaz; ortamı doğrular.
        Mevcut bir dosyanın üzerine yazmayı reddeder.
        """
        # 1. Ortam doğrulaması (otomatik env ataması yok!)
        cls._verify_test_environment(env_name=env_name)

        # 2. Hedef URL belirleme
        if db_path is None and not physical:
            url = "sqlite:///:memory:"
            is_memory = True
        elif db_path is None and physical:
            unique_path = cls.generate_unique_test_db_path()
            url = f"sqlite:///{unique_path.as_posix()}"
            is_memory = False
        else:
            raw = str(db_path).strip()
            if raw == ":memory:" or raw == "sqlite:///:memory:":
                url = "sqlite:///:memory:"
                is_memory = True
            elif "://" in raw:
                url = raw
                is_memory = ":memory:" in raw
            else:
                url = f"sqlite:///{Path(raw).as_posix()}"
                is_memory = False

        # 3. Fail-closed veritabanı ve yol doğrulaması (mevcut dosyanın üzerine yazma yasak!)
        cls.validate_test_database(url, env_name=env_name, allow_existing=False)

        # 4. Uygulamanın genel engine/SessionLocal'inden tamamen bağımsız yeni Engine oluştur
        engine_kwargs = {"echo": echo}
        if is_memory:
            engine_kwargs["connect_args"] = {"check_same_thread": False}
            engine_kwargs["poolclass"] = StaticPool
        else:
            engine_kwargs["connect_args"] = {"check_same_thread": False}

        test_engine = create_engine(url, **engine_kwargs)

        @event.listens_for(test_engine, "connect")
        def set_sqlite_pragma(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
        return test_engine, TestSessionLocal
