@echo off
rem ==========================================================================
rem  ВТОРАЯ СЕТКА, llama.cpp stock (3cf03257f, build-stock), ветка (а)
rem  «как есть»: без -ngl и без --n-cpu-moe, т.е. дефолт апстрима = расчёт на CPU.
rem  Смысл: проверить гипотезу «pp ~100 / tg ~3» ровно тем запуском, которым
rem  сервер стартует из коробки. Промпт короткий (~2.9k токенов), ответ 8 токенов,
rem  снять и холодный, и тёплый первый ответ (мерка сама даёт warm-пару).
rem  Окна 8k/32k/64k/96k: чем больше окно, тем сильнее виден CPU-режим.
rem  Порт 8096 (8092 занят stock-strata Q5, 8093 stock-strata IQ4_XS, 8094 stock llama GPU).
rem  Артефакты: glm/2026-11-08_session\stock-llama-<ctx>-stock-cpu.jsonl
rem ==========================================================================
setlocal
set "PY=C:\Projects\Strata-3060Ti\engine\.venv\Scripts\python.exe"
set "SP=E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\stock_point.py"
set "EXE=C:\Projects\Strata-3060Ti\llama-3cf\build-stock\bin\llama-server.exe"
set "MODEL=D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
set "PORT=8096"

if not exist "%EXE%" (echo [FAIL] нет стоковой сборки llama: %EXE% & exit /b 1)

call :point 8192
call :point 32768
call :point 65536
call :point 98304
exit /b 0

:point
echo === stock llama CPU ctx=%1 ===
"%PY%" "%SP%" --engine llama --ctx %1 --chars 6554 --port %PORT% --max-tokens 8 ^
  --boot-budget 1200 --busy-wait 600 --tag stock-cpu --model llama-stock-cpu -- ^
  "%EXE%" -m "%MODEL%" -c %1 --host 127.0.0.1 --port %PORT% -t 4
exit /b %errorlevel%
