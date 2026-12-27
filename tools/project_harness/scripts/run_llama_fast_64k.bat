@echo off
rem llama: быстрая модель (KAT IQ4_XS), окно 64k, q4_0 KV, без MTP.
rem При -ub 512: ncmoe 26 — 163.8/27.1 (максимум tg), ncmoe 28 — 266.3/25.2.
rem При -ub 2048 (этот скрипт) ncmoe 28 даёт 697.5/24.37; для ncmoe 26 замер не снят.
rem Для длинных документов лучше 28; здесь оставлено 26 как чатовый профиль.
setlocal
set "CUDA_DIR=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3"
set "ROOT=%~dp0.."
set "SERVER=%ROOT%\..\llama-master\build-master\bin\llama-server.exe"
set "MODEL=D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
if not exist "%SERVER%" (echo [FAIL] llama-server.exe not found & exit /b 1)
if not exist "%MODEL%" (echo [FAIL] model not found: %MODEL% & exit /b 1)
set "PATH=%CUDA_DIR%\bin\x64;%CUDA_DIR%\bin;%PATH%"
"%SERVER%" -m "%MODEL%" -c 65536 --n-cpu-moe 28 -ngl 99 ^
  -ctk q4_0 -ctv q4_0 -fa on --load-mode none -ub 2048 -b 2048 ^
  --host 127.0.0.1 --port 8081 -t 6 -tb 8 --alias kat-iq4xs
exit /b %errorlevel%
