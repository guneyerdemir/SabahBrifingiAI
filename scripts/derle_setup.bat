@echo off
setlocal
chcp 65001 > nul
echo ===============================================================
echo   Sabah Brifingi AI - Tek Dosya Windows Setup - Inno Setup 6
echo ===============================================================
echo.

cd /d "%~dp0\.."

set "ISCC_PATH="
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC_PATH=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" set "ISCC_PATH=C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if exist "C:\Program Files\Inno Setup 6\ISCC.exe" set "ISCC_PATH=C:\Program Files\Inno Setup 6\ISCC.exe"

if not defined ISCC_PATH goto :no_iscc

set "SRC_DIR=dist\SabahBrifingiAI"
if exist "dist\guncel\SabahBrifingiAI\SabahBrifingiAI.exe" set "SRC_DIR=dist\guncel\SabahBrifingiAI"

if not exist "%SRC_DIR%\SabahBrifingiAI.exe" goto :no_exe

echo [1/2] Kaynak paket: %SRC_DIR%
echo [2/2] SabahBrifingiAI_Setup_v1.0.0.exe olusturuluyor...
"%ISCC_PATH%" "/DSOURCE_DIR=..\%SRC_DIR%" installer\SabahBrifingiAI.iss
if errorlevel 1 goto :build_err

echo.
echo [BASARILI] Web sitenizden dagitilmaya hazir tek kurulum dosyasi olusturuldu:
echo   installer\output\SabahBrifingiAI_Setup_v1.0.0.exe
echo.
exit /b 0

:no_iscc
echo [UYARI] Inno Setup 6 - ISCC.exe bilgisayarinizda kurulu degil!
echo.
echo Kurmak icin PowerShell'de asagidaki tek satiri calistirabilirsiniz:
echo   winget install JRSoftware.InnoSetup
echo.
echo Kurulumdan sonra bu scripti tekrar calistiriniz.
exit /b 1

:no_exe
echo [HATA] Derlenmis SabahBrifingiAI.exe bulunamadi: %SRC_DIR%
echo Lutfen once scripts\derle_exe.bat ile EXE derlemesini tamamlayiniz.
exit /b 1

:build_err
echo.
echo [HATA] Setup olusturma sirasinda hata olustu!
exit /b 1
