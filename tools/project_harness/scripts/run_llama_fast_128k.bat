@echo off
rem llama: роль fast (KAT IQ4_XS), окно 128k, q4_0 KV, без MTP, ncmoe 32, -ub 8192, pinned.
rem Замер на master через этот профиль: pp 873.6 / tg 19.7-21.5, TTFT ~135 с.
rem Аудит VRAM 09.11 на SSD: при 30 — 900.33 / 19.48, но запас 816 МиБ (гейт >= 1 ГиБ не
rem пройден); при 32 — 866.55 / 18.77 при запасе 1628 МиБ, поэтому профиль переведён на 32.
rem На прежнем бинаре -ub 8192+pinned: 831.7-834.7 / 20.3-20.5 (4096: 800.5/18.9;
rem mmap: 585.6-654.6; -ub 2048 на +951: 598.0/19.25; -ub 128: 133 tok/s).
setlocal
set "CUDA_DIR=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3"
set "ROOT=%~dp0.."
set "SERVER=%ROOT%\..\llama-master\build-master\bin\llama-server.exe"
set "MODEL=D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
if not exist "%SERVER%" (echo [FAIL] llama-server.exe not found & exit /b 1)
if not exist "%MODEL%" (echo [FAIL] model not found: %MODEL% & exit /b 1)
set "PATH=%CUDA_DIR%\bin\x64;%CUDA_DIR%\bin;%PATH%"
"%SERVER%" -m "%MODEL%" -c 131072 --n-cpu-moe 32 -ngl 99 ^
  -ctk q4_0 -ctv q4_0 -fa on -ub 8192 -b 2048 --load-mode none ^
  --host 127.0.0.1 --port 8081 -t 6 -tb 8 --alias kat-iq4xs-128k
exit /b %errorlevel%
