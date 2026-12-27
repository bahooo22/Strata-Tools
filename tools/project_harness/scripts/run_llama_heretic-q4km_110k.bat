@echo off
rem llama: модель heretic Q4_K_M (19.78 ГиБ, qwen35moe, 256 экспертов/8 активных, MTP-тензоров нет),
rem окно 110k (110592), KV q4_0, -fa on, --load-mode none (pinned), ncmoe 33, -ub 8192.
rem Порт 8081, alias heretic-q4km-110k. Набор флагов перенесён с 96k/128k без перебора: окно
rem промежуточное, его задача — вернуть pp туда, где 128k на KV-потолке ещё не лежит.
rem
rem Замер (harness/reports/profiles.md, glm/2026-11-08_session/grid-heretic-q4km-2026-11-08.jsonl):
rem   мерка glm/scripts/llama_grid.py --family heretic-q4km --windows 110k (256 токенов, greedy).
rem   Предусловие: в llama_grid.py окна 110k ещё нет (её таблицы CTX/CHARS знают 64k, 80k, 96k,
rem   128k, 160k), без новой строки мерка отвечает "[FAIL] нет длины промпта для окон" и rc=1.
rem   Длину промпта для 110k сама не назначала — это решение заказчика.
rem   Ориентир с других флагов (128k, ncmoe 32, -ub 2048): 660.5 pp / 16.4 tg — для контекста, не для сверки.
rem
rem Приёмка (сервер поднимается 2-4 мин из-за веса модели в RAM):
rem   1) curl -s http://127.0.0.1:8081/v1/models  -> alias heretic-q4km-110k
rem   2) порог: pp на 110k и 122k возвращается к ~1000+ (порог задал заказчик, ЭТАП-J 08.11)
rem   3) pp/tg мерить штатной меркой glm/scripts/llama_grid.py, не ручным curl
rem   4) учёт: -ub 8192 при -b 2048 не действует — ubatch берётся минимумом от -b, фактически 2048
rem
rem Вариант с трассировкой уровней (-lv 4), вместо рабочей строки:
rem "%SERVER%" -m "%MODEL%" -c 110592 --n-cpu-moe 33 -ngl 99 -ctk q4_0 -ctv q4_0 -fa on ^
rem   -ub 8192 -b 2048 --load-mode none --host 127.0.0.1 --port 8081 -t 6 -tb 8 ^
rem   --alias heretic-q4km-110k -lv 4
setlocal
set "CUDA_DIR=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3"
set "ROOT=%~dp0.."
set "SERVER=%ROOT%\..\llama-master\build-master\bin\llama-server.exe"
set "MODEL=D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf"
if not exist "%SERVER%" (echo [FAIL] llama-server.exe not found & exit /b 1)
if not exist "%MODEL%" (echo [FAIL] model not found: %MODEL% & exit /b 1)
set "PATH=%CUDA_DIR%\bin\x64;%CUDA_DIR%\bin;%PATH%"
"%SERVER%" -m "%MODEL%" -c 110592 --n-cpu-moe 33 -ngl 99 ^
  -ctk q4_0 -ctv q4_0 -fa on -ub 8192 -b 2048 --load-mode none ^
  --host 127.0.0.1 --port 8081 -t 6 -tb 8 --alias heretic-q4km-110k
exit /b %errorlevel%
