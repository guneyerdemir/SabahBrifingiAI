@echo off
chcp 65001 > nul
echo ===================================================
echo   Sabah Brifingi AI - Windows EXE Derleme Scripti
echo ===================================================
echo.

if not exist ".venv\Scripts\pyinstaller.exe" (
    echo [HATA] .venv veya PyInstaller bulunamadi!
    echo Lutfen once 'setup.bat' calistiriniz.
    pause
    exit /b 1
)

echo [1/3] Onceki derleme dosyalari temizleniyor...
if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"

echo [2/3] PyInstaller ile masaustu uygulamasi derleniyor...
.venv\Scripts\pyinstaller.exe --noconfirm SabahBrifingiAI.spec

if errorlevel 1 (
    echo.
    echo [HATA] Derleme sirasinda hata olustu!
    pause
    exit /b 1
)

echo [3/4] Yalnizca guvenli ornek Excel/CSV sablonlari (uretim + sarkuteri + senaryolar) kopyalaniyor...
if exist "data\sample" (
    mkdir "dist\SabahBrifingiAI\data\sample" 2>nul
    xcopy /S /I /Y "data\sample\*.xlsx" "dist\SabahBrifingiAI\data\sample\" > nul 2>&1
    xcopy /S /I /Y "data\sample\*.csv" "dist\SabahBrifingiAI\data\sample\" > nul 2>&1
)

echo [3.5/4] Paket hijyen taramasi yapiliyor...
if exist "dist\SabahBrifingiAI\data\storage\sabah_brifingi.db" (
    echo [GUVENLIK HATASI] Gelistirici veritabani pakete sizdi! Derleme iptal edildi.
    exit /b 1
)
if exist "dist\SabahBrifingiAI\data\backups" (
    echo [GUVENLIK HATASI] Yedek klasoru pakete sizdi! Derleme iptal edildi.
    exit /b 1
)
if exist "dist\SabahBrifingiAI\data\storage\.machine_secret_key" (
    echo [GUVENLIK HATASI] Makine gizli anahtari pakete sizdi! Derleme iptal edildi.
    exit /b 1
)

echo.
echo [4/4] Temiz kurulum paketi basariyla derlendi!
echo EXE Konumu: dist\SabahBrifingiAI\SabahBrifingiAI.exe
echo Not: Kullanici verileri ilk calistirmada %%LOCALAPPDATA%%\SabahBrifingiAI\data altinda olusturulur.
echo.
pause
