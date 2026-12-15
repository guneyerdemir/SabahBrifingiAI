import os
import secrets
import sys
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional, Mapping


def resolve_data_dir(
    is_frozen: Optional[bool] = None,
    base_dir: Optional[Path] = None,
    env: Optional[Mapping[str, str]] = None
) -> Path:
    """
    Kalıcı uygulama veri klasörünü çözümler:
    1. `SABAH_DATA_DIR` ortam değişkeni verilmişse onu kullanır.
    2. Derlenmiş Windows EXE (frozen) modunda uygulama kurulum dizini dışında
       kullanıcıya ait kalıcı veri dizinini (`%LOCALAPPDATA%\\SabahBrifingiAI\\data`) kullanır.
    3. Kaynak kod (geliştirme) modunda proje kökü altındaki `data/` dizinini korur.
    """
    env_map = os.environ if env is None else env
    override = (env_map.get("SABAH_DATA_DIR") or "").strip()
    if override:
        return Path(override).expanduser().resolve()

    frozen = getattr(sys, "frozen", False) if is_frozen is None else bool(is_frozen)
    if frozen:
        local_app_data = (env_map.get("LOCALAPPDATA") or "").strip()
        if local_app_data:
            return Path(local_app_data) / "SabahBrifingiAI" / "data"
        return Path.home() / "AppData" / "Local" / "SabahBrifingiAI" / "data"

    root = base_dir if base_dir is not None else Path(__file__).resolve().parent.parent.parent.parent
    return root / "data"


# Eğer PyInstaller exe olarak çalışıyorsa exe'nin bulunduğu klasörü kök dizin yap
if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR))
else:
    BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent
    BUNDLE_DIR = BASE_DIR

DATA_DIR = resolve_data_dir(is_frozen=getattr(sys, "frozen", False), base_dir=BASE_DIR)
STORAGE_DIR = DATA_DIR / "storage"
SAMPLE_DIR = DATA_DIR / "sample"


def get_or_generate_secret_key() -> str:
    """Sabit anahtarları engeller; ortamdan veya makineye özel oluşturulan dosyadan güvenli anahtar yükler."""
    env_key = os.getenv("SECRET_KEY")
    if env_key and env_key != "local-secret-key-change-in-production-sabah-brifingi":
        return env_key

    key_file = STORAGE_DIR / ".machine_secret_key"
    if key_file.exists():
        try:
            stored = key_file.read_text(encoding="utf-8").strip()
            if stored and len(stored) >= 32:
                return stored
        except Exception:
            pass

    # İlk çalıştırmada makineye özel 64-bayt entropi ile anahtar üret
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    new_key = secrets.token_urlsafe(48)
    try:
        key_file.write_text(new_key, encoding="utf-8")
    except Exception:
        pass
    return new_key


class Settings(BaseSettings):
    PROJECT_NAME: str = "Sabah Brifingi AI — Üretim Yönetici Asistanı"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api"
    
    # SQLite default local database
    DATABASE_URL: str = f"sqlite:///{STORAGE_DIR / 'sabah_brifingi.db'}"
    
    # Storage settings
    DATA_DIR: Path = DATA_DIR
    STORAGE_DIR: Path = STORAGE_DIR
    BACKUP_DIR: Path = DATA_DIR / "backups"
    SAMPLE_DIR: Path = SAMPLE_DIR
    MAX_UPLOAD_SIZE_MB: int = 50
    
    # Security & Environment
    ENVIRONMENT: str = "production"
    SECRET_KEY: str = get_or_generate_secret_key()
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "app://local"
    ]
    
    # Optional AI integration settings
    AI_ENABLED: bool = True
    AI_PROVIDER: str = "INTERNAL" # INTERNAL, OPENAI, OLLAMA
    OPENAI_API_KEY: Optional[str] = None
    OPENAI_MODEL: str = "gpt-4o-mini"
    LOCAL_LLM_URL: Optional[str] = None # e.g. "http://localhost:11434/v1" for Ollama
    
    # Default Production Thresholds (Configurable)
    THRESHOLD_MIN_ATTAINMENT_PCT: float = 85.0    # Altı kritik
    THRESHOLD_WARNING_ATTAINMENT_PCT: float = 92.0 # Altı uyarı
    THRESHOLD_MAX_SCRAP_PCT: float = 3.5           # Üstü kritik fire
    THRESHOLD_WARNING_SCRAP_PCT: float = 2.5       # Üstü uyarı fire
    THRESHOLD_MAX_UNPLANNED_DOWNTIME_MIN: float = 60.0 # Üstü kritik duruş
    THRESHOLD_CHRONIC_DOWNTIME_COUNT: int = 3      # Günde 3+ mikro duruş kronik
    
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore"
    )

settings = Settings()

# Ensure required directories exist
STORAGE_DIR.mkdir(parents=True, exist_ok=True)
SAMPLE_DIR.mkdir(parents=True, exist_ok=True)

# Exe olarak çalışıyorsa YALNIZCA güvenli örnek şablonları (.xlsx/.csv, alt klasörler dahil) kopyala.
# Geliştirici veya müşteri veritabanı EXE içine asla gömülmez; temiz kurulumda boş DB oluşturulur.
if getattr(sys, "frozen", False):
    import shutil

    bundled_sample_dir = BUNDLE_DIR / "data" / "sample"
    if bundled_sample_dir.exists() and bundled_sample_dir.is_dir():
        for sample_file in bundled_sample_dir.rglob("*"):
            if not sample_file.is_file() or sample_file.suffix.lower() not in (".xlsx", ".csv"):
                continue
            rel = sample_file.relative_to(bundled_sample_dir)
            target_sample = SAMPLE_DIR / rel
            if not target_sample.exists():
                try:
                    target_sample.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(sample_file, target_sample)
                except Exception:
                    pass
