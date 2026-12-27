@echo off
rem llama: модель heretic Q4_K_M (19.78 ГиБ, qwen35moe, 256 экспертов/8 активных, MTP-тензоров нет),
rem окно 96k (98304), KV q4_0, -fa on, --load-mode none (pinned), ncmoe 33, -ub 2048.
rem ncmoe 33 держит запас VRAM ~1.2 ГиБ; при 30 запас был < 0.5 ГиБ, и prefill падал до 60.7 pp.
rem Порт 8081, alias heretic-q4km-96k. Флаги — как в run_llama_fast_96k.bat (лучший набор KAT на 96k),
rem чтобы точка llama была сопоставима с точкой Страты strata-heretic-q4km-96k того же окна.
rem
rem Замер 08.11 (ncmoe 33, 128 токенов ответа): pp 853.3 / tg 20.3 при 86 558 токенах
rem   (glm/2026-11-08_session/stageJ-ncmoe33-96k.txt). При ncmoe 30 точка нестабильна: утром 894.9,
rem   вечером 60.7 на том же бинаре — упирается в остаток видеопамяти.
rem
rem Приёмка (сервер поднимается 2-4 мин из-за веса модели в RAM):
rem   1) curl -s http://127.0.0.1:8081/v1/models  -> alias heretic-q4km-96k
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
"%SERVER%" -m "%MODEL%" -c 98304 --n-cpu-moe 33 -ngl 99 ^
  -ctk q4_0 -ctv q4_0 -fa on -ub 2048 -b 2048 --load-mode none ^
  --host 127.0.0.1 --port 8081 -t 6 -tb 8 --alias heretic-q4km-96k
exit /b %errorlevel%
