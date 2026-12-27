@echo off
rem llama: роль smart (llmfan Q5), окно 160k, q4_0 KV, без MTP, ncmoe 32, -ub 2048.
rem 160k на этой роли не измерялось. Риск RAM: модель 22.91 ГиБ, при нехватке поднять ncmoe
rem (34/36) или уменьшить окно; точка снимается только при прогнозе в пределах тайминг-гейта.
setlocal
set "CUDA_DIR=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3"
set "ROOT=%~dp0.."
set "SERVER=%ROOT%\..\llama-master\build-master\bin\llama-server.exe"
set "MODEL=D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Q5_K_M.gguf"
if not exist "%SERVER%" (echo [FAIL] llama-server.exe not found & exit /b 1)
if not exist "%MODEL%" (echo [FAIL] model not found: %MODEL% & exit /b 1)
set "PATH=%CUDA_DIR%\bin\x64;%CUDA_DIR%\bin;%PATH%"
"%SERVER%" -m "%MODEL%" -c 163840 --n-cpu-moe 32 -ngl 99 ^
  -ctk q4_0 -ctv q4_0 -fa on --load-mode none -ub 2048 -b 2048 ^
  --host 127.0.0.1 --port 8081 -t 6 -tb 8 --alias llmfan-q5-160k
exit /b %errorlevel%
