@echo off
setlocal
cd /d "%~dp0"
call "%~dp0_PYTHON_BUL.bat"
set "BUILD_ID=%RANDOM%_%RANDOM%"
set "PYI_WORK=%TEMP%\quantoria_pyi_work_%BUILD_ID%"
set "PYI_DIST=%TEMP%\quantoria_pyi_dist_%BUILD_ID%"
set "APP_OUT=dist\QuantoriaPDFStudio"
set "PACKAGE_KIND=TEST_ONLY"
set "BUILD_DIRS_OWNED="
set "RELEASE_MODE="
set "NO_PAUSE="
if /i "%~1"=="--release" set "RELEASE_MODE=1"
if /i "%~2"=="--release" set "RELEASE_MODE=1"
if /i "%~1"=="--nopause" set "NO_PAUSE=1"
if /i "%~2"=="--nopause" set "NO_PAUSE=1"

if not defined PY_EXE (
 echo Saglikli Python ortami ^(pypdfium2, PySide6^) bulunamadi. Once KUR_WINDOWS.bat calistirin.
 goto :failed
)
if exist "%PYI_WORK%" (
 echo Gecici derleme yolu cakismasi; yeniden deneyin.
 goto :failed
)
if exist "%PYI_DIST%" (
 echo Gecici dagitim yolu cakismasi; yeniden deneyin.
 goto :failed
)
set "BUILD_DIRS_OWNED=1"
if defined RELEASE_MODE (
 set "PACKAGE_KIND=RELEASE_CANDIDATE"
 "%PY_EXE%" release_gate.py --root . --release
 if errorlevel 1 (
  echo Ticari yayin engellendi. release_gate_report.json dosyasini inceleyin.
  goto :failed
 )
) else (
 echo TEST PAKETI: dagitmayin; EXE_OLUSTUR.bat --release ile yayin kapisini calistirin.
)
"%PY_EXE%" -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
 echo PyInstaller eksik. KUR_WINDOWS.bat ile requirements.txt bagimliliklarini kurun.
 goto :failed
)
"%PY_EXE%" -c "import winrt.runtime; import winrt.windows.foundation; import winrt.windows.services.store"
if errorlevel 1 (
 echo Store kutuphaneleri eksik. KUR_WINDOWS.bat ile bagimliliklari kurun.
 goto :failed
)
if not exist "QuantoriaPDFStudio.spec" (
 echo PyInstaller spec dosyasi bulunamadi.
 goto :failed
)

"%PY_EXE%" -m PyInstaller --noconfirm --clean --workpath "%PYI_WORK%" --distpath "%PYI_DIST%" "%CD%\QuantoriaPDFStudio.spec"
if errorlevel 1 (
 echo EXE olusturulamadi.
 goto :failed
)
if not exist "%PYI_DIST%\QuantoriaPDFStudio\QuantoriaPDFStudio.exe" (
 echo PyInstaller ciktisinda uygulama EXE'si bulunamadi.
 goto :failed
)

if not exist "dist" mkdir "dist"
if exist "%APP_OUT%" (
 move "%APP_OUT%" "dist\QuantoriaPDFStudio.previous_%BUILD_ID%" >nul
 if errorlevel 1 (
  echo Onceki EXE klasoru yedeklenemedi; mevcut ciktiniz korunuyor.
  goto :failed
 )
)
robocopy "%PYI_DIST%\QuantoriaPDFStudio" "%APP_OUT%" /E /XF desktop.ini /MT:4 /R:2 /W:2 /NFL /NDL /NJH /NJS
if errorlevel 8 (
 echo EXE ciktisi dist klasorune kopyalanamadi.
 if exist "%APP_OUT%" rmdir /s /q "%APP_OUT%"
 if exist "dist\QuantoriaPDFStudio.previous_%BUILD_ID%" move "dist\QuantoriaPDFStudio.previous_%BUILD_ID%" "%APP_OUT%" >nul
 goto :failed
)

"%PY_EXE%" -c "import shutil,sys; shutil.make_archive(sys.argv[1], 'zip', sys.argv[2])" "%CD%\dist\QuantoriaPDFStudio_%PACKAGE_KIND%_%BUILD_ID%" "%CD%\dist\QuantoriaPDFStudio"
if errorlevel 1 (
 echo Portable ZIP olusturulamadi; EXE klasoru dist altinda duruyor.
 goto :failed
)
echo EXE klasoru: %APP_OUT%
echo Portable ZIP: dist\QuantoriaPDFStudio_%PACKAGE_KIND%_%BUILD_ID%.zip
if exist "dist\QuantoriaPDFStudio.previous_%BUILD_ID%" echo Onceki cikti korunuyor: dist\QuantoriaPDFStudio.previous_%BUILD_ID%
if /i "%PACKAGE_KIND%"=="RELEASE_CANDIDATE" echo RELEASE_CANDIDATE imzalanmamistir; Authenticode imzasi ve dogrulamasi tamamlanmadan dagitmayin.
if defined BUILD_DIRS_OWNED rmdir /s /q "%PYI_WORK%" 2>nul
if defined BUILD_DIRS_OWNED rmdir /s /q "%PYI_DIST%" 2>nul
if not defined NO_PAUSE pause
exit /b 0

:failed
if defined BUILD_DIRS_OWNED rmdir /s /q "%PYI_WORK%" 2>nul
if defined BUILD_DIRS_OWNED rmdir /s /q "%PYI_DIST%" 2>nul
if not defined NO_PAUSE pause
exit /b 1
