@echo off
rem Гейты переезда sampler (сеанс 18.12): ninja strata x2 (пере-конфигурация cmake
rem + пересборка двух переехавших TU + линковка), второй ninja "no work to do",
rem qsa_rows_bench --rows - сквозная связность движка.
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
cd /d F:\tmp\build-nemotron-1217
set PATH=F:\CUDA\cuda-13.3\bin\x64;%PATH%
ninja strata
echo STRATA_RC=%ERRORLEVEL%
ninja strata
echo STRATA2_RC=%ERRORLEVEL%
ninja qsa_rows_bench
echo BENCH_RC=%ERRORLEVEL%
qsa_rows_bench.exe --rows
echo ROWS_RC=%ERRORLEVEL%
echo GATES-SAMPLER-MOVE-DONE
exit /b 0