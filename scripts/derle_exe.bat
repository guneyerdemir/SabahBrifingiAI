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

echo [3/4] data klasoru dist dagitimina kopyalaniyor...
if exist "data" xcopy /E /I /Y "data" "dist\SabahBrifingiAI\data" > nul

echo.
echo [4/4] Derleme basariyla tamamlandi!
echo EXE Konumu: dist\SabahBrifingiAI\SabahBrifingiAI.exe
echo.
pause
