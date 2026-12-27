@echo off
rem llama: модель heretic Q4_K_M (19.78 ГиБ, qwen35moe, 256 экспертов/8 активных, MTP-тензоров нет),
rem окно 160k (163840), KV q4_0, -fa on, --load-mode none (pinned), ncmoe 33, -ub 2048.
rem Порт 8081, alias heretic-q4km-160k. ncmoe 33 выбран по перебору 08.11: при 30 prefill падал
rem (не хватало VRAM), при 36 — 658 pp, при 33 — 777 pp, запас VRAM ~0.8 ГиБ.
rem
rem Замер 08.11 (ncmoe 33, 128 токенов ответа): pp 777.4 / tg 18.2 при 139 262 токенах
rem   (glm/2026-11-08_session/stageJ-ncmoe33-windows.txt).
rem
rem Приёмка (сервер поднимается 2-4 мин; на 160k KV — проверка, что RAM хватило):
rem   1) curl -s http://127.0.0.1:8081/v1/models  -> alias heretic-q4km-160k
rem   2) harness/scripts/sum_moe_cache.py по логу: слоты экспертов не «0 of 256»
rem   3) pp/tg мерить штатной меркой, не ручным curl
setlocal
set "CUDA_DIR=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3"
set "ROOT=%~dp0.."
set "SERVER=%ROOT%\..\llama-master\build-master\bin\llama-server.exe"
set "MODEL=D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf"
if not exist "%SERVER%" (echo [FAIL] llama-server.exe not found & exit /b 1)
if not exist "%MODEL%" (echo [FAIL] model not found: %MODEL% & exit /b 1)
set "PATH=%CUDA_DIR%\bin\x64;%CUDA_DIR%\bin;%PATH%"
"%SERVER%" -m "%MODEL%" -c 163840 --n-cpu-moe 33 -ngl 99 ^
  -ctk q4_0 -ctv q4_0 -fa on -ub 2048 -b 2048 --load-mode none ^
  --host 127.0.0.1 --port 8081 -t 6 -tb 8 --alias heretic-q4km-160k
exit /b %errorlevel%
