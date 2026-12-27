@echo off
rem llama.cpp: профиль для KAT IQ4_XS (оба движка), 32k, KV q4_0, эксперты на CPU.
rem   run_llama_32k.bat [ctx] [model]
rem Бинарник — vendored third_party\llama.cpp внутри engine (наши сборки llama-server).
setlocal
set "CUDA_DIR=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3"
set "ROOT=%~dp0.."
set "ENGINE=%ROOT%\..\engine"
set "SERVER=%ROOT%\..\llama-master\build-master\bin\llama-server.exe"
set "MODEL=%~2"
if "%MODEL%"=="" set "MODEL=D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
set "CTX=%~1"
if "%CTX%"=="" set "CTX=32768"

if not exist "%SERVER%" (echo [FAIL] llama-server.exe not found & exit /b 1)
if not exist "%MODEL%" (echo [FAIL] model not found: %MODEL% & exit /b 1)
set "PATH=%CUDA_DIR%\bin\x64;%CUDA_DIR%\bin;%PATH%"

"%SERVER%" -m "%MODEL%" -c %CTX% --n-cpu-moe 26 -ngl 99 ^
  -ctk q4_0 -ctv q4_0 -fa on --load-mode none -ub 2048 -b 2048 ^
  --host 127.0.0.1 --port 8081 -t 6 -tb 8 --alias kat-iq4xs
exit /b %errorlevel%
