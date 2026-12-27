@echo off
rem llama: роль smart (llmfan Q5), окно 96k, q4_0 KV, без MTP, ncmoe 33, -ub 2048.
rem Точка 05.11 на этом окне: pp 714.0 (журнал E:\tmp\llama-q5-smart-96k.log, 42 интервала).
rem Аудит 09.11: при 30 запас 365 МиБ и обвал (monitor 7827 МиБ, 63 Вт, 1 % memory);
rem при 33 — pp 678.7 / tg 18.0, запас 976 МиБ. Обвал — вытеснение VRAM, не состояние машины.
setlocal
set "CUDA_DIR=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3"
set "ROOT=%~dp0.."
set "SERVER=%ROOT%\..\llama-master\build-master\bin\llama-server.exe"
set "MODEL=D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Q5_K_M.gguf"
if not exist "%SERVER%" (echo [FAIL] llama-server.exe not found & exit /b 1)
if not exist "%MODEL%" (echo [FAIL] model not found: %MODEL% & exit /b 1)
set "PATH=%CUDA_DIR%\bin\x64;%CUDA_DIR%\bin;%PATH%"
"%SERVER%" -m "%MODEL%" -c 98304 --n-cpu-moe 33 -ngl 99 ^
  -ctk q4_0 -ctv q4_0 -fa on --load-mode none -ub 2048 -b 2048 ^
  --host 127.0.0.1 --port 8081 -t 6 -tb 8 --alias llmfan-q5-96k
exit /b %errorlevel%
