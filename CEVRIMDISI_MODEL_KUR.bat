@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
cd /d "%~dp0"
call "%~dp0_PYTHON_BUL.bat"
if not defined PY_EXE (
  echo [HATA] Saglikli Python ortami ^(pypdfium2, PySide6^) bulunamadi. Once KUR_WINDOWS.bat calistirin.
  pause
  exit /b 1
)
"%PY_EXE%" -m pip --version >nul 2>&1
if errorlevel 1 (
  echo [BILGI] pip onariliyor...
  "%PY_EXE%" -m ensurepip --upgrade --default-pip
  if errorlevel 1 goto fail
)
set "SRC=%~1"
set "TGT=%~2"
"%PY_EXE%" -m pip install --upgrade argostranslate
if errorlevel 1 goto fail
if /I "%SRC%"=="all8" (
  echo [BILGI] 8 uygulama dili icin temel EN odakli cevrim disi modeller kuruluyor...
  for %%P in ("en tr" "tr en" "en fr" "fr en" "en es" "es en" "en pt" "pt en" "en zh" "zh en" "en ja" "ja en" "en ar" "ar en") do (
    for /f "tokens=1,2" %%A in (%%P) do (
      echo   -^> %%A -^> %%B
      "%PY_EXE%" install_argos_model.py "%%A" "%%B"
    )
  )
  echo [BASARILI] 8 dil cevrim disi ceviri modelleri islendi.
  pause
  exit /b 0
)
if "%SRC%"=="" set "SRC=en"
if "%TGT%"=="" set "TGT=tr"
"%PY_EXE%" install_argos_model.py "%SRC%" "%TGT%"
if errorlevel 1 goto fail
echo [BASARILI] %SRC% -^> %TGT% cevrim disi ceviri modeli kuruldu.
pause
exit /b 0
:fail
echo [HATA] Kurulum tamamlanamadi. Yukaridaki ayrintilara bakin.
pause
exit /b 1
