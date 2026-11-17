@echo off
chcp 65001 >nul
echo ========================================================
echo   Sabah Brifingi AI — Başlatılıyor...
echo   (Yerel Sunucu: http://localhost:8000)
echo ========================================================
echo.

cd /d "%~dp0\.."

rem This script is the loopback-only local development launcher.
set ENVIRONMENT=development

if not exist ".venv" (
    echo Sanal ortam bulunamadı. Önce setup.bat çalıştırılıyor...
    call scripts\setup.bat
)

echo Tarayıcı açılıyor...
start http://localhost:8000

echo Yerel FastAPI sunucusu başlatılıyor. Kapatmak için bu pencereyi kapatın veya Ctrl+C yapın.
.venv\Scripts\python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
