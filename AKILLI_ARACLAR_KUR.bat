@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
call "%~dp0_PYTHON_BUL.bat"
if not defined PY_EXE (echo Saglikli Python ortami bulunamadi. Once KUR_WINDOWS.bat calistirin. & pause & exit /b 1)
"%PY_EXE%" -m pip --version >nul 2>&1
if errorlevel 1 (
  "%PY_EXE%" -m ensurepip --upgrade --default-pip
  if errorlevel 1 (echo pip onarilamadi. & pause & exit /b 1)
)
"%PY_EXE%" -m pip install "deep-translator>=1.11,<2"
pause
