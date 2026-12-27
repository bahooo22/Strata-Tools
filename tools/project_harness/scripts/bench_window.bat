@echo off
rem Лесенка окна на KAT IQ4_XS: ctx, резерв VRAM, MMQ_KQ и KV-тип — рычаги.
rem   bench_window.bat <ctx> [reserve_mib] [mmq_kq] [chunk] [cpu_threads] [kv_type]
rem Полный вывод — logs\window-<ctx>-<reserve>-<mmq>-<kv>.log
setlocal
set "CUDA_DIR=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3"
set "ROOT=%~dp0.."
set "ENGINE=%ROOT%\..\engine"
set "MODEL=D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
set "EXE=%ENGINE%\build\strata-q36.exe"
set "CTX=%~1"
if "%CTX%"=="" set "CTX=16384"
set "RESERVE=%~2"
if "%RESERVE%"=="" set "RESERVE=768"
set "MMQ=%~3"
if "%MMQ%"=="" set "MMQ=1"
set "CHUNK=%~4"
if "%CHUNK%"=="" set "CHUNK=128"
set "THREADS=%~5"
if "%THREADS%"=="" set "THREADS=4"
set "KV=%~6"
if "%KV%"=="" set "KV=q4_0"

if not exist "%EXE%" (echo [FAIL] engine not found: %EXE% & exit /b 1)
if not exist "%MODEL%" (echo [FAIL] model not found: %MODEL% & exit /b 1)
set "PATH=%CUDA_DIR%\bin\x64;%CUDA_DIR%\bin;%PATH%"
set "STRATA_MMQ_KQ=%MMQ%"
if not exist "%ROOT%\logs" mkdir "%ROOT%\logs"
set "LOG=%ROOT%\logs\window-%CTX%-%RESERVE%-%MMQ%-%KV%.log"

"%EXE%" --native "%MODEL%" --max-context %CTX% --chunk %CHUNK% --no-graph ^
  --batch 1 --mtp 0 --cpu-threads %THREADS% --vram-reserve-mib %RESERVE% --kv-type %KV% ^
  --bench-pp 128 --bench-tg 16 > "%LOG%" 2>&1
type "%LOG%"
exit /b %errorlevel%
