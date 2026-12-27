@echo off
rem llama: роль general (HauhauCS IQ4_XS, быстрая общая), окно 96k, q4_0, без MTP, ncmoe 32.
rem Замер 08.11: pp 838.9 / tg 18.64 при 86 558 токенах (ncmoe 28 — 270.8: карта была занята).
rem Аудит 09.11: при 30 — pp 973.4, запас 787 МиБ; при 32 — pp 936.4, запас 1555 МиБ; 32 ради запаса.
setlocal
set "CUDA_DIR=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3"
set "ROOT=%~dp0.."
set "SERVER=%ROOT%\..\llama-master\build-master\bin\llama-server.exe"
set "MODEL=G:\Strata+Llama\Models\HauhauCS\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf"
if not exist "%SERVER%" (echo [FAIL] llama-server.exe not found & exit /b 1)
if not exist "%MODEL%" (echo [FAIL] model not found: %MODEL% & exit /b 1)
set "PATH=%CUDA_DIR%\bin\x64;%CUDA_DIR%\bin;%PATH%"
"%SERVER%" -m "%MODEL%" -c 98304 --n-cpu-moe 32 -ngl 99 ^
  -ctk q4_0 -ctv q4_0 -fa on --load-mode none -ub 2048 -b 2048 ^
  --host 127.0.0.1 --port 8081 -t 6 -tb 8 --alias hauhaucs-96k
exit /b %errorlevel%
