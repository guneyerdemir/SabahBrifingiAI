@echo off
chcp 65001 >nul
echo ========================================================
echo   Sabah Brifingi AI — Otomatik Kurulum Sihirbazı
echo ========================================================
echo.

cd /d "%~dp0\.."

echo [1/5] Python Sanal Ortamı (venv) Kontrol Ediliyor...
if not exist ".venv" (
    echo Sanal ortam oluşturuluyor...
    python -m venv .venv
    if errorlevel 1 (
        echo HATA: Python bulunamadı! Lütfen Python 3.11+ kurulu olduğundan emin olun.
        pause
        exit /b 1
    )
)

echo [2/5] Backend Bağımlılıkları Yükleniyor...
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\pip install -r backend\requirements.txt
if errorlevel 1 (
    echo HATA: Python paketleri yüklenirken hata oluştu!
    pause
    exit /b 1
)

echo [3/5] Frontend Bağımlılıkları Yükleniyor...
cd frontend
call npm install
if errorlevel 1 (
    echo HATA: Node.js paketleri yüklenemedi!
    cd ..
    pause
    exit /b 1
)

echo [4/5] Frontend Üretim Sürümü Derleniyor...
call npm run build
if errorlevel 1 (
    echo HATA: Frontend build başarısız!
    cd ..
    pause
    exit /b 1
)
cd ..

echo [5/5] Örnek Üretim Verileri Oluşturuluyor...
.venv\Scripts\python scripts\generate_sample_data.py

echo.
echo ========================================================
echo   Tebrikler! Kurulum Başarıyla Tamamlandı.
echo   Uygulamayı başlatmak için scripts\baslat.bat dosyasını çalıştırabilirsiniz.
echo ========================================================
pause
