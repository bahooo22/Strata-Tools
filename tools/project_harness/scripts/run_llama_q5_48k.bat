@echo off
rem llama.cpp: рабочий профиль для llmfan46 Native-MTP Q5_K_S — 48k, MTP n_max=8, KV q4_0.
rem   run_llama_q5_48k.bat [ctx] [model]
rem Замеры: pp 192.7 / tg 32.70 при 8017 МиБ VRAM (см. docs\mtp-vs-not.md).
setlocal
set "CUDA_DIR=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3"
set "ROOT=%~dp0.."
set "ENGINE=%ROOT%\..\engine"
set "SERVER=%ROOT%\..\llama-master\build-master\bin\llama-server.exe"
set "MODEL=%~2"
if "%MODEL%"=="" set "MODEL=D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Q5_K_M.gguf"
set "CTX=%~1"
if "%CTX%"=="" set "CTX=48000"

if not exist "%SERVER%" (echo [FAIL] llama-server.exe not found & exit /b 1)
if not exist "%MODEL%" (echo [FAIL] model not found: %MODEL% & exit /b 1)
set "PATH=%CUDA_DIR%\bin\x64;%CUDA_DIR%\bin;%PATH%"

"%SERVER%" -m "%MODEL%" -c %CTX% --n-cpu-moe 32 -ngl 99 ^
  -ctk q4_0 -ctv q4_0 -fa on --load-mode none -ub 2048 -b 2048 ^
  --spec-type draft-mtp --spec-draft-n-max 8 ^
  --host 127.0.0.1 --port 8081 -t 6 -tb 8 --alias llmfan-q5
exit /b %errorlevel%
