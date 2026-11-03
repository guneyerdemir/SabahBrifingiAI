@echo off
chcp 65001 >nul
echo ========================================================
echo   Sabah Brifingi AI — Otomatik Test Paketi (pytest)
echo ========================================================
echo.

cd /d "%~dp0\.."

.venv\Scripts\python -m pytest backend\tests -v --tb=short
pause
