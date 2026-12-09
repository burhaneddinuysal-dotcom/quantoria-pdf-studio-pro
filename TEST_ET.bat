@echo off
setlocal
cd /d "%~dp0"
call "%~dp0_PYTHON_BUL.bat"
if not defined PY_EXE (
  echo Saglikli Python ortami ^(pypdfium2, PySide6^) bulunamadi. Once KUR_WINDOWS.bat calistirin.
  pause
  exit /b 1
)
"%PY_EXE%" -m pytest -q
pause
