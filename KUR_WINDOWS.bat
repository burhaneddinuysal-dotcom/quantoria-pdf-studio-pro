@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
where py >nul 2>&1
if errorlevel 1 (
  echo Python yoneticisi bulunamadi. https://www.python.org/downloads/ adresinden Python 3.11 veya 3.12 kurun.
  pause
  exit /b 1
)
set "VENV_BASE=%LOCALAPPDATA%\QuantoriaPDFStudio"
if not defined LOCALAPPDATA set "VENV_BASE=%CD%"
set "VENV_DIR=%VENV_BASE%\.venv"
if not exist "%VENV_BASE%" mkdir "%VENV_BASE%"
if not exist "%VENV_DIR%\Scripts\python.exe" (
  py -3.11 -m venv "%VENV_DIR%" 2>nul
  if errorlevel 1 py -3.12 -m venv "%VENV_DIR%"
  if errorlevel 1 (
    echo Python 3.11/3.12 bulunamadi. Kurulum tamamlanamadi.
    pause
    exit /b 1
  )
)
"%VENV_DIR%\Scripts\python.exe" -m pip --version >nul 2>&1
if errorlevel 1 call "%VENV_DIR%\Scripts\python.exe" -m ensurepip --upgrade --default-pip
call "%VENV_DIR%\Scripts\python.exe" -m pip install --upgrade pip
call "%VENV_DIR%\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
 echo Kutuphane kurulumu basarisiz.
 pause
 exit /b 1
)
"%VENV_DIR%\Scripts\python.exe" -c "import pypdfium2, PySide6, pypdf" >nul 2>&1
if errorlevel 1 (
 echo [HATA] Temel PDF kutuphaneleri dogrulanamadi.
 pause
 exit /b 1
)
echo Kurulum tamamlandi ^(%VENV_DIR%^). BASLAT.bat ile acabilirsiniz.
pause
