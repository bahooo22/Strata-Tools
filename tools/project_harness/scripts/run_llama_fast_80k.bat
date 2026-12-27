@echo off
rem llama: роль fast (KAT IQ4_XS), окно 80k, q4_0 KV, без MTP, ncmoe 28.
rem Замер при -ub 2048: pp 676.7 / tg 23.02, TTFT 116 с; при -ub 512 было
rem 260.0 / 23.75, TTFT 301 с (серия +951, prompt_n 78 306).
setlocal
set "CUDA_DIR=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3"
set "ROOT=%~dp0.."
set "SERVER=%ROOT%\..\llama-master\build-master\bin\llama-server.exe"
set "MODEL=D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
if not exist "%SERVER%" (echo [FAIL] llama-server.exe not found & exit /b 1)
if not exist "%MODEL%" (echo [FAIL] model not found: %MODEL% & exit /b 1)
set "PATH=%CUDA_DIR%\bin\x64;%CUDA_DIR%\bin;%PATH%"
"%SERVER%" -m "%MODEL%" -c 81920 --n-cpu-moe 28 -ngl 99 ^
  -ctk q4_0 -ctv q4_0 -fa on --load-mode none -ub 2048 -b 2048 ^
  --host 127.0.0.1 --port 8081 -t 6 -tb 8 --alias kat-iq4xs-80k
exit /b %errorlevel%
