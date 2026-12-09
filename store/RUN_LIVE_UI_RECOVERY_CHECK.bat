@echo off
setlocal
pushd "%~dp0.."

call "_PYTHON_BUL.bat"
if errorlevel 1 (
  echo [HATA] Saglikli Python ortami bulunamadi. Once KUR_WINDOWS.bat calistirin.
  popd
  exit /b 1
)

"%PY_EXE%" "%~dp0live_ui_recovery_check.py" %*
set "RC=%ERRORLEVEL%"
popd
exit /b %RC%
