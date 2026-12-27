@echo off
rem Чат/API Страты на локальном GGUF. Конфиги — harness\config\strata-<slug>.json.
rem   run_strata_chat.bat              kat-iq4xs (KAT IQ4_XS, 16k, q4_0 KV, MTP 2 + draft-vocab)
rem   run_strata_chat.bat kat-q5       KAT Q5 (ssm Q8_0), 48k
rem   run_strata_chat.bat llmfan-q5   llmfan46 Native-MTP Q5, 48k
rem Дополнительные аргументы уходят в terminal\serve\server.py (например, --lazy).
setlocal
set "CUDA_DIR=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3"
set "ROOT=%~dp0.."
set "ENGINE=%ROOT%\..\engine"
set "CFG_DIR=%ROOT%\config"
set "PY=%ENGINE%\.venv\Scripts\python.exe"

set "SLUG=kat-iq4xs"
if not "%~1"=="" set "SLUG=%~1"
set "CFG=%CFG_DIR%\strata-%SLUG%.json"
set "PORT=8082"
if not "%~2"=="" set "PORT=%~2"

if not exist "%PY%" (echo [FAIL] venv python not found: %PY% & exit /b 1)
if not exist "%CFG%" (echo [FAIL] config not found: %CFG% & exit /b 1)
set "PATH=%CUDA_DIR%\bin\x64;%CUDA_DIR%\bin;%PATH%"

"%PY%" "%ENGINE%\terminal\serve\server.py" --engine strata --config "%CFG%" --port %PORT%
exit /b %errorlevel%
