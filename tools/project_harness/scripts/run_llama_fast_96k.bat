@echo off
rem llama: роль fast (KAT IQ4_XS), окно 96k, q4_0 KV, без MTP, ncmoe 32, -ub 8192, pinned, --load-mode none.
rem Аудит 09.11 (монитор nvidia-smi): при 30 — pp 769.6, запас VRAM 780 МиБ; при 32 — pp 941.2,
rem запас 1607 МиБ. 32 выбран ради запаса: обвал prefill на этой карте — вытеснение весов.
rem Порт 8081, alias kat-iq4xs-96k.
rem
rem Что уже измерено на этой модели (harness/reports/profiles.md, план 05.11):
rem   96k, -ub 2048 (прежний профиль):  pp 644.6 / tg 21.2
rem   128k, -ub 8192 (run_llama_fast_128k.bat): pp 873.6 / tg 19.7-21.5, TTFT ~135 с
rem   -ub 8192 на 96k — НЕ мерилось; этот профиль закрывает пробел (пункт блока «прогоны»).
rem Ожидание по аналогии с 128k: pp выше 644.6 за счёт меньшего числа expert-копий на чанк;
rem цифру даёт только прогон, в комментарии её нет намеренно.
rem
rem Тест приёмки (не запускать вслепую — сервер поднимается ~2-4 мин из-за 19 ГиБ весов):
rem   1) этот bat, потом  curl -s http://127.0.0.1:8081/v1/models  -> alias kat-iq4xs-96k
rem   2) harness/scripts/sum_moe_cache.py по логу: слоты экспертов не «0 of 256»
rem   3) промер pp/tg штатной командой профиля (gateway), не ручным curl
setlocal
set "CUDA_DIR=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3"
set "ROOT=%~dp0.."
set "SERVER=%ROOT%\..\llama-master\build-master\bin\llama-server.exe"
set "MODEL=D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
if not exist "%SERVER%" (echo [FAIL] llama-server.exe not found & exit /b 1)
if not exist "%MODEL%" (echo [FAIL] model not found: %MODEL% & exit /b 1)
set "PATH=%CUDA_DIR%\bin\x64;%CUDA_DIR%\bin;%PATH%"
"%SERVER%" -m "%MODEL%" -c 98304 --n-cpu-moe 32 -ngl 99 ^
  -ctk q4_0 -ctv q4_0 -fa on -ub 8192 -b 2048 --load-mode none ^
  --host 127.0.0.1 --port 8081 -t 6 -tb 8 --alias kat-iq4xs-96k
exit /b %errorlevel%
