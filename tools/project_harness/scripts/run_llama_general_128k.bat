@echo off
rem llama: роль general (HauhauCS IQ4_XS, быстрая общая), окно 128k, q4_0 KV, без MTP,
rem ncmoe 32, -ub 8192, pinned (--load-mode none) — как у fast на 128k.
rem Аудит VRAM 09.11 на SSD: HauhauCS при 32 — pp 876.99 / tg 19.34, запас 1357 МиБ.
rem Прежняя точка KAT IQ4_XS при 30 — 873.6 / 19.7-21.5; 32 убирает тесноту видеопамяти.
setlocal
set "CUDA_DIR=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3"
set "ROOT=%~dp0.."
set "SERVER=%ROOT%\..\llama-master\build-master\bin\llama-server.exe"
set "MODEL=G:\Strata+Llama\Models\HauhauCS\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf"
if not exist "%SERVER%" (echo [FAIL] llama-server.exe not found & exit /b 1)
if not exist "%MODEL%" (echo [FAIL] model not found: %MODEL% & exit /b 1)
set "PATH=%CUDA_DIR%\bin\x64;%CUDA_DIR%\bin;%PATH%"
"%SERVER%" -m "%MODEL%" -c 131072 --n-cpu-moe 32 -ngl 99 ^
  -ctk q4_0 -ctv q4_0 -fa on -ub 8192 -b 2048 --load-mode none ^
  --host 127.0.0.1 --port 8081 -t 6 -tb 8 --alias hauhaucs-128k
exit /b %errorlevel%
