@echo off
setlocal
set "QUANTORIA_DEVELOPMENT=1"
cd /d "%~dp0"
call "%~dp0_PYTHON_BUL.bat"
if not defined PY_EXE (
  echo [HATA] Saglikli Python ortami ^(pypdfium2, PySide6^) bulunamadi.
  echo Once KUR_WINDOWS.bat dosyasini calistirin.
  pause
  exit /b 1
)
"%PY_EXE%" main.py %*
if errorlevel 1 (
 echo [HATA] Uygulama baslatilamadi. Yukaridaki hata mesajini paylasin.
 pause
)
endlocal
