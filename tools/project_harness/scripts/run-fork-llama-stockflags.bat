@echo off
rem ==========================================================================
rem  КОНТРОЛЬНЫЕ ТОЧКИ #266: форковый llama.cpp (build-master) ровно на
rem  СТОКОВОМ наборе флагов.
rem  Зачем: в дельте "сток против форка" (glm\2026-11-08_session\stock-vs-fork-delta.md)
rem  у форковых llama-точек 96k и 128k стоит -ub 8192, а у стоковой лесенки 2048,
rem  поэтому pp-дельта включает и смену -ub, и наши патчи движка. Здесь патчи
rem  остаются, -ub возвращается к стоковому 2048: разница против сетки 07.11 = вклад
rem  -ub, разница против стока = вклад патчей.
rem  Модель, промпт и метод съёмки те же, что в стоковой лесенке: KAT IQ4_XS,
rem  master.txt символами (98304 -> 260000, 131072 -> 380000), temperature 0.
rem  Отличия от стоковой лесенки намеренные: другой exe (наш build-master), ответ
rem  256 токенов (как в сетке форка, а не 64) и порт 8081.
rem  Артефакты: glm\2026-11-08_session\stock-llama-<ctx>-fork-ub2048.jsonl
rem  (тот же stock_point.py, тег отличает первичник от стокового).
rem ==========================================================================
setlocal
set "PY=C:\Projects\Strata-3060Ti\engine\.venv\Scripts\python.exe"
set "SP=E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\stock_point.py"
set "EXE=C:\Projects\Strata-3060Ti\llama-master\build-master\bin\llama-server.exe"
set "MODEL=D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
set "GATE=powershell -NoProfile -ExecutionPolicy Bypass -File C:\Projects\Strata-3060Ti\harness\scripts\gate_ram.ps1"
set "PORT=8081"
set "MAXT=256"
set "TAG=fork-ub2048"

if not exist "%EXE%" (echo [FAIL] нет форковой сборки llama: %EXE% & exit /b 1)

rem Один прогон за раз: лесенка heretic/llmfan/HauhauCS и стоковые пересъёмки имеют
rem приоритет, этот скрипт запускают только когда GPU свободен.
call :point 98304  260000
if errorlevel 1 exit /b 1
call :point 131072 380000
if errorlevel 1 exit /b 1
exit /b 0

:point
echo === fork llama, stock flag set, ctx=%1 chars=%2 ===
%GATE% 24
"%PY%" "%SP%" --engine llama --ctx %1 --port %PORT% --chars %2 --reserve 128 ^
  --max-tokens %MAXT% --busy-wait 600 --boot-budget 900 --tag %TAG% --model llama-fork-ub2048 -- ^
  "%EXE%" -m "%MODEL%" -c %1 --host 127.0.0.1 --port %PORT% ^
  -ngl 99 --n-cpu-moe 30 -ctk q4_0 -ctv q4_0 -fa on -b 2048 -ub 2048 -t 6 -tb 8
exit /b %errorlevel%
