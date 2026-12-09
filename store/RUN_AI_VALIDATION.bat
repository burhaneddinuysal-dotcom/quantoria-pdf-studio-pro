@echo off
setlocal
pushd "%~dp0.."

call "_PYTHON_BUL.bat"
if errorlevel 1 (
  echo [HATA] Saglikli Python ortami bulunamadi. Once KUR_WINDOWS.bat calistirin.
  popd
  exit /b 1
)

set "MANIFEST=%~1"
if not defined MANIFEST set "MANIFEST=%~dp0ai_validation_manifest.csv"

if not exist "%MANIFEST%" (
  echo [BILGI] Manifest dosyasi bulunamadi: "%MANIFEST%"
  echo 1^) store\ai_validation_manifest_template.csv dosyasini store\ai_validation_manifest.csv olarak kopyalayin.
  echo 2^) Gercek bagimsiz human/ai PDF yollarini girip tekrar calistirin.
  echo Alternatif olarak v1.0 sezgisel kapsam siniri beyani icin bkz: store\AI_DOGRULAMA_REHBERI.md
  popd
  exit /b 2
)

echo Bagimsiz AI dogrulamasi calistiriliyor: "%MANIFEST%"
"%PY_EXE%" "ai_validation.py" "%MANIFEST%" --threshold 68 --output "ai_validation_result.json"
if errorlevel 1 (
  echo [HATA] ai_validation.py basarisiz oldu. Manifest satirlari ve PDF erisimini kontrol edin.
  popd
  exit /b 1
)

echo.
echo Basarili! Sonucu release_evidence.json dosyasina islemek icin:
echo   store\UPDATE_RELEASE_EVIDENCE.bat --ai-validation-result "ai_validation_result.json"
popd
exit /b 0
