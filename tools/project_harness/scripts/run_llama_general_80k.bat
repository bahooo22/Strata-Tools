@echo off
rem llama: роль general (HauhauCS IQ4_XS, быстрая общая), окно 80k, q4_0, без MTP, ncmoe 30.
rem Замер 08.11 при ncmoe 30: pp 868.8 / tg 19.00 при 77 350 токенах. Прежняя точка 684.7 при 28 —
rem это упор в VRAM, а не свойство окна: на 96k при 28 было 270.8 против 838.9 при 30.
setlocal
set "CUDA_DIR=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3"
set "ROOT=%~dp0.."
set "SERVER=%ROOT%\..\llama-master\build-master\bin\llama-server.exe"
set "MODEL=G:\Strata+Llama\Models\HauhauCS\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf"
if not exist "%SERVER%" (echo [FAIL] llama-server.exe not found & exit /b 1)
if not exist "%MODEL%" (echo [FAIL] model not found: %MODEL% & exit /b 1)
set "PATH=%CUDA_DIR%\bin\x64;%CUDA_DIR%\bin;%PATH%"
"%SERVER%" -m "%MODEL%" -c 81920 --n-cpu-moe 30 -ngl 99 ^
  -ctk q4_0 -ctv q4_0 -fa on --load-mode none -ub 2048 -b 2048 ^
  --host 127.0.0.1 --port 8081 -t 6 -tb 8 --alias hauhaucs-80k
exit /b %errorlevel%
