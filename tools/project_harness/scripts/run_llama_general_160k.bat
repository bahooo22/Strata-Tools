@echo off
rem llama: роль general (HauhauCS IQ4_XS, быстрая общая), окно 160k, q4_0, без MTP, ncmoe 28.
rem 160k не измерялось. ncmoe 32 взят с запасом: на 96k 28 не хватило (карта 7969/8192, pp 270.8),
rem при 30 та же точка дала 838.9. Модель IQ4_XS 17,44 ГиБ; при нехватке RAM/VRAM уменьшать окно.
setlocal
set "CUDA_DIR=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3"
set "ROOT=%~dp0.."
set "SERVER=%ROOT%\..\llama-master\build-master\bin\llama-server.exe"
set "MODEL=G:\Strata+Llama\Models\HauhauCS\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf"
if not exist "%SERVER%" (echo [FAIL] llama-server.exe not found & exit /b 1)
if not exist "%MODEL%" (echo [FAIL] model not found: %MODEL% & exit /b 1)
set "PATH=%CUDA_DIR%\bin\x64;%CUDA_DIR%\bin;%PATH%"
"%SERVER%" -m "%MODEL%" -c 163840 --n-cpu-moe 28 -ngl 99 ^
  -ctk q4_0 -ctv q4_0 -fa on --load-mode none -ub 2048 -b 2048 ^
  --host 127.0.0.1 --port 8081 -t 6 -tb 8 --alias hauhaucs-160k
exit /b %errorlevel%
