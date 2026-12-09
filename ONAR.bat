@echo off
chcp 65001 >nul
cd /d "%~dp0"
call "%~dp0_PYTHON_BUL.bat"
if defined PY_EXE (
  "%PY_EXE%" ONAR.py
) else (
  py -3 ONAR.py
  if errorlevel 1 python ONAR.py
)
pause
