@echo off
rem llama: роль general (HauhauCS IQ4_XS, быстрая общая), окно 64k, q4_0, без MTP, ncmoe 28.
rem Замер 08.11: pp 901.0 / tg 19.47 при 64 641 токене; при ncmoe 30 та же точка дала 882.6 —
rem на 64k 28 достаточно, запас по VRAM кончается на 80k и выше (там нужен 30).
setlocal
set "CUDA_DIR=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3"
set "ROOT=%~dp0.."
set "SERVER=%ROOT%\..\llama-master\build-master\bin\llama-server.exe"
set "MODEL=G:\Strata+Llama\Models\HauhauCS\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf"
if not exist "%SERVER%" (echo [FAIL] llama-server.exe not found & exit /b 1)
if not exist "%MODEL%" (echo [FAIL] model not found: %MODEL% & exit /b 1)
set "PATH=%CUDA_DIR%\bin\x64;%CUDA_DIR%\bin;%PATH%"
"%SERVER%" -m "%MODEL%" -c 65536 --n-cpu-moe 28 -ngl 99 ^
  -ctk q4_0 -ctv q4_0 -fa on --load-mode none -ub 2048 -b 2048 ^
  --host 127.0.0.1 --port 8081 -t 6 -tb 8 --alias hauhaucs-64k
exit /b %errorlevel%
