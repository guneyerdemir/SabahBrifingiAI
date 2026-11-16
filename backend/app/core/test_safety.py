"""
SabahBrifingiAI — Test Veritabanı Güvenlik ve İzolasyon Modülü (Test Database Guard)

Gerçek müşteri ve geliştirme veritabanlarının kazara test verileriyle bozulmasını,
üzerine yazılmasını veya silinmesini engelleyen katı güvenlik kuralları içerir.
"""

import os
import sys
import shutil
import re
from pathlib import Path
from datetime import datetime
from typing import Optional, Tuple, Union
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent


class SecurityViolationError(PermissionError):
    """Güvenlik denetimi başarısız olduğunda fırlatılan kritik güvenlik istisnası."""
    pass


class TestDatabaseGuard:
    """
    Test ortamı ve veritabanı güvenliğini denetleyen merkezi bekçi.
    Üretim veya geliştirme veritabanı bağlantılarını kesin olarak reddeder.
    """

    # Yalnızca bu test tenant kimlikleri üzerinde temizleme ve manipülasyon yapılabilir
    ALLOWED_TEST_TENANT_IDS = {"T-RET", "T-OTHER", "T-MFG", "T-TEST", "T-TEST-ISOLATION"}

    # Üretim veya geliştirme göstergeleri (Kesinlikle yasak)
    FORBIDDEN_PROD_DEV_PATTERNS = [
        re.compile(r"sabah_brifingi\.db$", re.IGNORECASE),
        re.compile(r"production", re.IGNORECASE),
        re.compile(r"dev\.db$", re.IGNORECASE),
        re.compile(r"development", re.IGNORECASE),
        re.compile(r"live", re.IGNORECASE),
        re.compile(r"musteri", re.IGNORECASE),
        re.compile(r"gercek", re.IGNORECASE),
    ]

    @classmethod
    def get_url_from_target(cls, url_or_engine: Union[str, Engine]) -> str:
        """Engine veya str nesnesinden normalize edilmiş veritabanı URL'sini alır."""
        import urllib.parse
        if isinstance(url_or_engine, Engine):
            raw = str(url_or_engine.url)
        else:
            raw = str(url_or_engine).strip()
        return urllib.parse.unquote(raw)

    @classmethod
    def validate_test_database(cls, url_or_engine: Union[str, Engine], env_name: Optional[str] = None) -> bool:
        """
        Veritabanı URL'sini ve çalışma ortamını katı kurallara göre doğrular.
        Herhangi bir uygunsuzluk durumunda SecurityViolationError fırlatır.
        """
        # 1. Ortam Değişkeni Doğrulaması
        active_env = (env_name or os.getenv("SABAH_ENV") or os.getenv("ENVIRONMENT") or "").strip().lower()
        is_pytest = os.getenv("PYTEST_CURRENT_TEST") is not None

        if active_env != "test" and not is_pytest:
            raise SecurityViolationError(
                f"🚨 GÜVENLİK İHLALİ: Test veri üretimi yalnızca açıkça tanımlanmış TEST ortamında çalışabilir.\n"
                f"Aktif Ortam: '{active_env or 'TANIMSIZ'}'\n"
                f"Lütfen ortamı 'SABAH_ENV=test' olarak ayarlayınız."
            )

        # 2. Veritabanı URL Çözümleme
        db_url = cls.get_url_from_target(url_or_engine)
        if not db_url:
            raise SecurityViolationError("🚨 GÜVENLİK İHLALİ: Veritabanı URL'si boş veya tanımsız!")

        # 3. Yasaklı Üretim ve Geliştirme İsim Kalıpları Kontrolü
        # URL içinde 'test' kelimesi geçse dahi doğrudan sabah_brifingi.db veya production ise reddet
        for pattern in cls.FORBIDDEN_PROD_DEV_PATTERNS:
            if pattern.search(db_url):
                # İstisna: Eğer açıkça 'test_sabah_brifingi.db' veya 'sabah_brifingi_test.db' ise ve 'test' varsa izin ver
                base_name = Path(db_url.split("///")[-1]).name if "///" in db_url else db_url
                if "test" not in base_name.lower():
                    raise SecurityViolationError(
                        f"🚨 GÜVENLİK İHLALİ: Üretim veya geliştirme veritabanı bağlantısı tespit edildi!\n"
                        f"Hedef URL: {db_url}\n"
                        f"Gerçek müşteri/geliştirme verilerinin silinmesini önlemek amacıyla işlem derhal durduruldu."
                    )

        # 4. İzin Verilen Test Veritabanı Kalıpları Doğrulaması
        is_in_memory = ":memory:" in db_url or "sqlite:///:memory:" in db_url
        has_test_in_name = "test" in db_url.lower()

        if not (is_in_memory or has_test_in_name):
            raise SecurityViolationError(
                f"🚨 GÜVENLİK İHLALİ: Veritabanı adı test ortamına ait olarak doğrulanamadı.\n"
                f"Hedef URL: {db_url}\n"
                f"Test veritabanı URL'si ':memory:' olmalı veya adında 'test' kelimesi içermelidir (Örn: sabah_test.db)."
            )

        return True

    @classmethod
    def backup_physical_test_db_if_exists(cls, url_or_path: Union[str, Path]) -> Optional[Path]:
        """
        Fiziksel bir SQLite test dosyası mevcutsa, üzerine yazılmadan veya temizlenmeden önce
        zaman damgalı bir yedeğini alır.
        """
        raw_path = str(url_or_path)
        if "sqlite:///" in raw_path:
            raw_path = raw_path.replace("sqlite:///", "")

        # In-memory ise yedekleme gerekmez
        if ":memory:" in raw_path or not raw_path:
            return None

        p = Path(raw_path)
        if p.exists() and p.is_file() and p.stat().st_size > 0:
            backup_dir = p.parent / "backups"
            backup_dir.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            backup_file = backup_dir / f"{p.stem}_{timestamp}.bak"
            shutil.copy2(p, backup_file)
            print(f"[GÜVENLİK] Mevcut test veritabanı yedeklendi: {backup_file.name}")
            return backup_file

        return None

    @classmethod
    def assert_tenant_is_test(cls, tenant_id: str) -> None:
        """
        Silme veya değiştirme işlemi yapılmak istenen tenant'ın onaylı bir test tenant'ı olduğunu doğrular.
        Gerçek müşteri ID'si verilirse istisna fırlatır.
        """
        if tenant_id not in cls.ALLOWED_TEST_TENANT_IDS:
            raise SecurityViolationError(
                f"🚨 GÜVENLİK İHLALİ: Gerçek müşteri tenant'ı ({tenant_id}) üzerinde test silme/yazma işlemi ENGELLENDİ!\n"
                f"Yalnızca izin verilen test kiracıları üzerinde işlem yapılabilir: {cls.ALLOWED_TEST_TENANT_IDS}"
            )

    @classmethod
    def create_safe_test_engine(
        cls,
        db_path: Optional[str] = None,
        echo: bool = False
    ) -> Tuple[Engine, sessionmaker]:
        """
        Yalnızca doğrulanmış ve güvenli bir test veritabanı motoru (Engine) ve oturum oluşturucu (SessionLocal) üretir.
        Varsayılan olarak izole `:memory:` SQLite oluşturur.
        """
        os.environ["SABAH_ENV"] = "test"

        if db_path is None:
            url = "sqlite:///:memory:"
        else:
            url = f"sqlite:///{db_path}" if not db_path.startswith("sqlite") else db_path

        # Güvenlik doğrulamasını çalıştır
        cls.validate_test_database(url, env_name="test")

        # Fiziksel dosya ise yedeğini al
        if not (":memory:" in url):
            cls.backup_physical_test_db_if_exists(url)

        test_engine = create_engine(
            url,
            connect_args={"check_same_thread": False} if "sqlite" in url else {},
            echo=echo
        )

        # SQLite foreign key kısıtlamalarını aktif tut
        if "sqlite" in url:
            @event.listens_for(test_engine, "connect")
            def set_sqlite_pragma(dbapi_connection, connection_record):
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

        TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
        return test_engine, TestSessionLocal
