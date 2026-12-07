@echo off
setlocal enabledelayedexpansion
rem LEEBKIT by LEEBLAAB - download piper TTS + voice models into vo/models/ (needs internet once)
cd /d "%~dp0"

set "PY311=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
if not exist "%PY311%" set "PY311=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not exist "%PY311%" set "PY311=%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
if not exist "%PY311%" (
  echo [LEEBKIT] ERROR: Python 3.11-3.13 not found under %LOCALAPPDATA%\Programs\Python
  echo           piper TTS needs it - install Python 3.11 or set LEEBKIT_PY311 to its python.exe.
  pause & exit /b 1
)

echo [LEEBKIT] installing piper-tts into Python 3.11...
call "%PY311%" -m pip install -q piper-tts==1.8.0 || (echo [LEEBKIT] ERROR: pip install piper-tts failed. & pause & exit /b 1)

if not exist vo\models mkdir vo\models
pushd vo\models

rem Remove the two legacy installer voices whose source-data terms are not
rem suitable for commercial use: Lessac is research-only; Ryan is NC-SA.
del /q en_US-lessac-medium.onnx en_US-lessac-medium.onnx.json en_US-lessac-medium.MODEL_CARD 2>nul
del /q en_US-ryan-high.onnx en_US-ryan-high.onnx.json en_US-ryan-high.MODEL_CARD 2>nul

rem --- Only voices with commercial-use-compatible source terms are offered.
rem Kristin uses LibriVox public-domain recordings; Alba uses CC BY 4.0.
rem Lessac (research-only) and Ryan (CC BY-NC-SA) are deliberately excluded.
call :get en_US-kristin-medium "en/en_US/kristin/medium"
call :get en_GB-alba-medium    "en/en_GB/alba/medium"

popd
echo [LEEBKIT] voices in vo\models:
dir /b vo\models\*.onnx 2>nul
echo [LEEBKIT] done - restart the app to see new voices in the Voice dropdown.
pause
exit /b 0

:get
set "V=%~1"
set "P=%~2"
if exist "%V%.onnx" if exist "%V%.onnx.json" if exist "%V%.MODEL_CARD" (echo [LEEBKIT] %V% already present & exit /b 0)
echo [LEEBKIT] downloading %V% ...
curl -sSL --retry 3 --fail -o "%V%.onnx"      "https://huggingface.co/rhasspy/piper-voices/resolve/main/%P%/%V%.onnx"      || (echo [LEEBKIT] WARN: download failed for %V% \(no internet?\) & del /q "%V%.onnx" 2>nul & exit /b 0)
curl -sSL --retry 3 --fail -o "%V%.onnx.json" "https://huggingface.co/rhasspy/piper-voices/resolve/main/%P%/%V%.onnx.json" || (echo [LEEBKIT] WARN: config download failed for %V% & del /q "%V%.onnx" 2>nul & exit /b 0)
curl -sSL --retry 3 --fail -o "%V%.MODEL_CARD" "https://huggingface.co/rhasspy/piper-voices/resolve/main/%P%/MODEL_CARD" || (echo [LEEBKIT] WARN: model license card missing for %V% - voice disabled & del /q "%V%.onnx" "%V%.onnx.json" "%V%.MODEL_CARD" 2>nul & exit /b 0)
exit /b 0
