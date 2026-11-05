import os
import sys
from pathlib import Path

# Proje kök dizinini sys.path'e ekle (doğrudan python main.py çalıştırıldığında ModuleNotFoundError önlemek için)
ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from backend.app.core.config import settings
from backend.app.models.base import Base, engine, SessionLocal
from backend.app.models.settings import SystemSetting
from backend.app.api.router import api_router
from backend.app.core.scheduler import automation_scheduler
from backend.app.reporting.email_dispatcher import email_dispatcher, SmtpSettings
from backend.app.analytics.calendar_manager import calendar_manager, CalendarSettings

# Veritabanı tablolarını yerel/geliştirme ortamında veya ilk kurulumda güvenli başlat
if settings.ENVIRONMENT in ("development", "test") or not (settings.STORAGE_DIR / "sabah_brifingi.db").exists():
    Base.metadata.create_all(bind=engine)



@asynccontextmanager
async def lifespan(app: FastAPI):
    # Başlangıç: DB ayarlarını yükle ve zamanlayıcıyı başlat
    db = SessionLocal()
    try:
        automation_scheduler.load_config_from_db(db)
        
        smtp_setting = db.query(SystemSetting).filter(SystemSetting.key == "smtp_config").first()
        if smtp_setting and smtp_setting.value_json:
            email_dispatcher.settings = SmtpSettings(**smtp_setting.value_json)
            
        cal_setting = db.query(SystemSetting).filter(SystemSetting.key == "calendar_config").first()
        if cal_setting and cal_setting.value_json:
            calendar_manager.settings = CalendarSettings(**cal_setting.value_json)

        thresh_setting = db.query(SystemSetting).filter(SystemSetting.key == "thresholds_config").first()
        if thresh_setting and thresh_setting.value_json:
            from backend.app.api.settings import apply_thresholds_to_runtime
            apply_thresholds_to_runtime(thresh_setting.value_json)
    except Exception as e:
        print(f"Ayar yükleme uyarısı: {e}")
    finally:
        db.close()

    try:
        automation_scheduler.start()
    except Exception as e:
        print(f"Otomasyon zamanlayıcısı başlatılamadı: {e}")

    yield

    # Kapanış: Zamanlayıcıyı durdur
    automation_scheduler.stop()


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="KOBİ Fabrikaları İçin Yerel ve Güvenli Sabah Brifingi Yönetici Asistanı",
    lifespan=lifespan
)

# CORS Güvenlik Yapılandırması (Yalnızca izinli yerel arayüz originleri ve güvenli metodlar)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=["Content-Type", "Authorization", "X-Requested-With", "X-Tenant-ID", "Accept"],
)

# API yönlendiricisini ekle
app.include_router(api_router, prefix=settings.API_V1_STR)

# Sağlık kontrolü
@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "project": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "database": "sqlite_ready"
    }

# Frontend statik dosyalarını bağla (eğer build edilmiş dist/ varsa)
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")

    @app.get("/{full_path:path}")
    def serve_frontend(full_path: str):
        file_path = FRONTEND_DIST / full_path
        if file_path.exists() and file_path.is_file():
            return FileResponse(str(file_path))
        return FileResponse(str(FRONTEND_DIST / "index.html"))

if __name__ == "__main__":
    import uvicorn
    print(f"Sabah Brifingi AI başlatılıyor: http://127.0.0.1:8000")
    uvicorn.run("backend.app.main:app", host="127.0.0.1", port=8000, reload=True)
