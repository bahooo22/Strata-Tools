@echo off
rem ==========================================================================
rem  ВТОРАЯ СЕТКА, Стоковая Strata (upstream 146df3c4, build-stock, KV fp32)
rem  на ТОЙ ЖЕ модели, что и сетка 07.11: KAT IQ4_XS.
rem  Прошлый прогон (run-stock-strata.bat) шёл на KAT Q5_K_S - для «до/после»
rem  нужна та же модель, иначе pp/tg несопоставимы.
rem  Дефолт без FA / super-chunk / KV q4_0 / vram-reserve: этих флагов в стоке нет.
rem  Окна 2k 4k 8k 16k 24k 32k 40k. 32k/40k могут не влезть в 8 ГиБ VRAM - тогда
rem  в JSONL ляжет error, и это тоже результат (предел стока по памяти).
rem  Мера: glm/scripts/stock_point.py, промпт E:\tmp\master.txt, temperature 0.
rem  Артефакты: glm/2026-11-08_session\stock-strata-<ctx>-iq4xs.jsonl
rem ==========================================================================
setlocal
set "PY=C:\Projects\Strata-3060Ti\engine\.venv\Scripts\python.exe"
set "MEASURER=E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\stock_point.py"
set "CFG=C:\Projects\Strata-3060Ti\harness\config\stock-strata-iq4xs.json"
set "SRC=C:\Projects\Strata-3060Ti\engine-stock"
set "EXE=%SRC%\build-stock\strata-q36.exe"
set "PORT=8093"

if not exist "%EXE%" (echo [FAIL] нет стоковой сборки: %EXE% & exit /b 1)

call :point 2048
call :point 4096
call :point 8192
call :point 16384
call :point 24576
call :point 32768
call :point 40960
exit /b 0

:point
echo === stock strata IQ4_XS ctx=%1 ===
"%PY%" "%MEASURER%" --engine strata --ctx %1 --port %PORT% ^
  --cwd "%SRC%" --model stock-strata-iq4xs --max-tokens 64 --busy-wait 600 --boot-budget 900 ^
  --tag iq4xs --strata-config "%CFG%" -- ^
  "%PY%" -m serve.server --engine strata --config @CFG@ --port %PORT%
exit /b %errorlevel%
