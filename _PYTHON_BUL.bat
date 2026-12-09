@echo off
set "PY_EXE="
set "CAND="

if defined QUANTORIA_PYTHON (
  call :check "%QUANTORIA_PYTHON%"
  if defined PY_EXE goto :done
)

if defined LOCALAPPDATA (
  call :check "%LOCALAPPDATA%\QuantoriaPDFStudio\.venv\Scripts\python.exe"
  if defined PY_EXE goto :done
)

if defined USERPROFILE (
  call :check "%USERPROFILE%\.gemini\antigravity\scratch\quantoria_venv\Scripts\python.exe"
  if defined PY_EXE goto :done
)

call :check ".venv\Scripts\python.exe"
if defined PY_EXE goto :done

:done
set "CAND="
if defined PY_EXE exit /b 0
exit /b 1

:check
set "CAND=%~1"
if not defined CAND goto :eof
if not exist "%CAND%" goto :eof
"%CAND%" -c "import pypdfium2, PySide6, pypdf" >nul 2>&1
if errorlevel 1 goto :eof
set "PY_EXE=%CAND%"
goto :eof
