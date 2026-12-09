@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" "UST_MENUYU_SADELESTIR.py"
) else (
  py -3 "UST_MENUYU_SADELESTIR.py"
  if errorlevel 1 python "UST_MENUYU_SADELESTIR.py"
)
if errorlevel 1 (
 echo.
 echo Guncelleme tamamlanamadi. Yukaridaki hatayi paylasin.
) else (
 echo.
 echo Programi BASLAT.bat ile yeniden acabilirsiniz.
)
pause
