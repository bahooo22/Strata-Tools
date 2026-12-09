@echo off
rem ==========================================================================
rem  ВТОРАЯ СЕТКА, llama.cpp stock (3cf03257f, build-stock), ветка (б)
rem  «штатные флаги апстрима»: GPU + KV q4_0 + FA, без правок движка.
rem  Модель та же, что в сетке 07.11: KAT IQ4_XS.
rem  Длины промпта — те же символы master.txt, что в сетке 07.11 (окно -> chars):
rem  64k 190000, 80k 230000, 96k 260000, 128k 380000, 160k 440000.
rem  Раньше здесь стоял --fill 0.88, и точки выходили на 66-71 % окна вместо ~92-99 %:
rem  сравнение «сток против форка» по разному заполнению некорректно, поэтому длина
rem  задаётся явно. Фактическое число токенов видно в prompt_tokens каждой строки JSONL.
rem  Если промпт не влезает, мерка сама укорачивает его по отказу сервера
rem  (stock_point.py --selftest проверяет разбор обоих диалектов).
rem  Артефакты: glm\2026-11-08_session\stock-llama-<ctx>-stock-gpu.jsonl
rem ==========================================================================
setlocal
set "PY=C:\Projects\Strata-3060Ti\engine\.venv\Scripts\python.exe"
set "SP=E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\stock_point.py"
set "EXE=C:\Projects\Strata-3060Ti\llama-3cf\build-stock\bin\llama-server.exe"
set "MODEL=D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
set "GATE=powershell -NoProfile -ExecutionPolicy Bypass -File C:\Projects\Strata-3060Ti\harness\scripts\gate_ram.ps1"
set "PORT=8094"

if not exist "%EXE%" (echo [FAIL] нет стоковой сборки llama: %EXE% & exit /b 1)

rem Аргументы «ctx chars» снимают одну точку и выходят: лесенка не перезапускается ради
rem одного окна (160k добавился позже остальных).
rem MAXT/TAG переопределяются из окружения: 64 токена дали сдвиг tg против 256-токенных
rem точек форка, поэтому той же лесенкой снимается пара «256 токенов» в отдельный тег,
rem не затирая первичник stock-llama-<ctx>-stock-gpu.jsonl.
if "%MAXT%"=="" set "MAXT=64"
if "%TAG%"=="" set "TAG=stock-gpu"
if not "%~1"=="" (
  call :point %1 %2
  exit /b %errorlevel%
)

call :point 65536  190000
if errorlevel 1 exit /b 1
call :point 81920  230000
if errorlevel 1 exit /b 1
call :point 98304  260000
if errorlevel 1 exit /b 1
call :point 131072 380000
if errorlevel 1 exit /b 1
call :point 163840 440000
if errorlevel 1 exit /b 1
exit /b 0

:point
echo === stock llama GPU ctx=%1 chars=%2 ===
%GATE% 24
"%PY%" "%SP%" --engine llama --ctx %1 --port %PORT% --chars %2 --reserve 128 ^
  --max-tokens %MAXT% --busy-wait 600 --boot-budget 900 --tag %TAG% --model llama-stock-gpu -- ^
  "%EXE%" -m "%MODEL%" -c %1 --host 127.0.0.1 --port %PORT% ^
  -ngl 99 --n-cpu-moe 30 -ctk q4_0 -ctv q4_0 -fa on -b 2048 -ub 2048 -t 6 -tb 8
exit /b %errorlevel%
