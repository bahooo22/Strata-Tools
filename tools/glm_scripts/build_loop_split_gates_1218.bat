@echo off
rem Гейты резки loop_adapter.cu на 5 .cuh частей (сеанс 18.12): сборка
rem q4_lite компилирует этот TU (STRATA_WITH_LOOP_BUILD ON), поэтому
rem ninja strata x2 (пересборка TU из частей + линковка) и
rem qsa_rows_bench --rows - сквозная связность движка.
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
set PATH=F:\CUDA\cuda-13.3\bin;%PATH%
cd /d F:\tmp\build-nemotron-1217
ninja strata
echo STRATA_RC=%ERRORLEVEL%
ninja strata
echo STRATA2_RC=%ERRORLEVEL%
ninja qsa_rows_bench
echo BENCH_RC=%ERRORLEVEL%
qsa_rows_bench.exe --rows
echo ROWS_RC=%ERRORLEVEL%
echo GATES-LOOP-SPLIT-DONE
exit /b 0