@echo off
chcp 65001 >nul
echo ========================================================
echo   Sabah Brifingi AI — Masaüstü (PySide6) Başlatılıyor...
echo ========================================================
echo.

cd /d "%~dp0\.."

if not exist ".venv" (
    echo Sanal ortam bulunamadı. Lütfen önce kurulumu tamamlayın.
    pause
    exit /b
)

echo Masaüstü uygulaması açılıyor...
start "" ".venv\Scripts\pythonw.exe" desktop\app.py
exit
