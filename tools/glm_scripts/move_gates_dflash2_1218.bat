@echo off
rem Гейты переезда dflash2 (сеанс 18.12): реконфигурация + ninja strata (три
rem переименованных TU в dflash2/), сборка и запуск фичевых бенчей
rem (dflash2_ring_test - вердикт кольца drafter'а, dflash2_attn_bench - тайминг
rem внимания на случайных K/V). Коды возврата каждой ступени печатаются явно.
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
cd /d F:\tmp\build-nemotron-1217
set PATH=F:\CUDA\cuda-13.3\bin\x64;%PATH%
ninja strata
echo STRATA_RC=%ERRORLEVEL%
ninja dflash2_attn_bench dflash2_ring_test
echo BENCH_RC=%ERRORLEVEL%
dflash2_ring_test.exe
echo RING_RC=%ERRORLEVEL%
dflash2_attn_bench.exe 20 2047
echo ATTN_RC=%ERRORLEVEL%
exit /b 0