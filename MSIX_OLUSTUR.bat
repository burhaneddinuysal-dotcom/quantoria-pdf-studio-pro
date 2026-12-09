@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "VERSION=%~1"
set "BUILD_MODE="
if /i "%~1"=="--release" (
 set "BUILD_MODE=-Release"
 set "VERSION=%~2"
)
if not defined VERSION set "VERSION=1.0.0.0"
if not "%BUILD_MODE%"=="-Release" echo TEST PAKETI: release kapisi gecilmeden dagitilamaz.
echo Partner Center Package/Identity degerleri gerekli.
set /p IDNAME=Package Identity Name: 
set /p PUBLISHER=Package Publisher (ornek CN=...): 
set /p PUBDISPLAY=Publisher Display Name (bos = Quantoria Labs): 
if "%PUBDISPLAY%"=="" set "PUBDISPLAY=Quantoria Labs"
powershell -NoProfile -ExecutionPolicy Bypass -File "store\BUILD_MSIX.ps1" -IdentityName "%IDNAME%" -Publisher "%PUBLISHER%" -PublisherDisplayName "%PUBDISPLAY%" -Version "%VERSION%" %BUILD_MODE%
if errorlevel 1 goto :failed
echo MSIX olusturma tamamlandi.
pause
exit /b 0

:failed
echo MSIX olusturma basarisiz. Windows SDK, kimlik, dosyalar ve release gate raporunu kontrol edin.
pause
exit /b 1
