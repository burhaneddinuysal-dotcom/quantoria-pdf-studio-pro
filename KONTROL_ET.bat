@echo off
setlocal
cd /d "%~dp0"
call "%~dp0_PYTHON_BUL.bat"
if defined PY_EXE (
  "%PY_EXE%" KONTROL_ET.py
) else (
  where py >nul 2>nul
  if not errorlevel 1 (
    py -3 KONTROL_ET.py
  ) else (
    python KONTROL_ET.py
  )
)
if errorlevel 1 (
 echo.
 echo Sorun suruyor. KUR_WINDOWS.bat dosyasini tekrar calistirin.
)
pause
