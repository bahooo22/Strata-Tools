@echo off
rem Базовый прогон bench-pp/bench-tg на KAT IQ4_XS: 16k, q4_0 KV, MTP 2 + draft-vocab.
rem Дополнительные аргументы передаются движку.
setlocal
set "CUDA_DIR=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3"
set "ROOT=%~dp0.."
set "ENGINE=%ROOT%\..\engine"
set "MODEL=D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
set "EXE=%ENGINE%\build\strata-q36.exe"

if not exist "%EXE%" (echo [FAIL] %EXE% not found, run build_strata.bat & exit /b 1)
if not exist "%MODEL%" (echo [FAIL] model not found: %MODEL% & exit /b 1)
set "PATH=%CUDA_DIR%\bin\x64;%CUDA_DIR%\bin;%PATH%"

"%EXE%" --native "%MODEL%" --max-context 16384 --chunk 128 --no-graph ^
  --batch 1 --mtp 2 --draft-vocab 8192 --kv-type q4_0 --vram-reserve-mib 768 ^
  --bench-pp 128 --bench-tg 16 %*
exit /b %errorlevel%
