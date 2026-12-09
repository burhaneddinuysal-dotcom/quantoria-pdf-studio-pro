@echo off
setlocal
cd /d "%~dp0"
call "%~dp0_PYTHON_BUL.bat"
if not defined PY_EXE (echo Saglikli Python ortami ^(pypdfium2, PySide6^) bulunamadi. & exit /b 1)
"%PY_EXE%" -m pytest -q
if errorlevel 1 exit /b 1
"%PY_EXE%" benchmark_pdf.py
if errorlevel 1 exit /b 1
"%PY_EXE%" release_gate.py --root . --release
