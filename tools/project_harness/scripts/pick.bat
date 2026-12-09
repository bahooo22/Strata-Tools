@echo off
rem Единая точка входа: gateway на 127.0.0.1:8080 (память, сжатие, чекпойнты).
rem   pick.bat            запуск с gateway\config.json
rem   pick.bat <config>   другой конфиг
rem Бэкенды поднимаются отдельно: run_llama_q5_48k.bat (8081) и run_strata_chat.bat kat-iq4xs (8082).
setlocal
set "ROOT=%~dp0.."
set "ENGINE=%ROOT%\..\engine"
set "PY=%ENGINE%\.venv\Scripts\python.exe"
set "CFG=%ROOT%\gateway\config.json"
if not "%~1"=="" set "CFG=%~1"
if not exist "%PY%" (echo [FAIL] venv python not found: %PY% & exit /b 1)
if not exist "%CFG%" (echo [FAIL] config not found: %CFG% & exit /b 1)
cd /d "%ROOT%"
"%PY%" "%ROOT%\gateway\server.py" --config "%CFG%" --port 8080
exit /b %errorlevel%
