@echo off
rem llama: роль smart (llmfan Q5), окно 128k, q4_0 KV, без MTP, ncmoe 32, -ub 2048.
rem Точка 07.11: pp 660.52 / tg 16.40 при 115 116 токенах промпта (журнал
rem E:\tmp\llama-heretic-128k.log, итоговые строки prompt eval time). 08.11 та же роль
rem на другой сборке дала 55.2 — состояние машины, разбор в разделе 5
rem docs\measurements\grid-2026-11-08.md.
setlocal
set "CUDA_DIR=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3"
set "ROOT=%~dp0.."
set "SERVER=%ROOT%\..\llama-master\build-master\bin\llama-server.exe"
set "MODEL=D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Q5_K_M.gguf"
if not exist "%SERVER%" (echo [FAIL] llama-server.exe not found & exit /b 1)
if not exist "%MODEL%" (echo [FAIL] model not found: %MODEL% & exit /b 1)
set "PATH=%CUDA_DIR%\bin\x64;%CUDA_DIR%\bin;%PATH%"
"%SERVER%" -m "%MODEL%" -c 131072 --n-cpu-moe 32 -ngl 99 ^
  -ctk q4_0 -ctv q4_0 -fa on --load-mode none -ub 2048 -b 2048 ^
  --host 127.0.0.1 --port 8081 -t 6 -tb 8 --alias llmfan-q5-128k
exit /b %errorlevel%
