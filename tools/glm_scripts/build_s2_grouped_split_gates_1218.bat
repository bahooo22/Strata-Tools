@echo off
rem Гейты резки s2/s2_expert_grouped.cu на 8 .cuh частей (сеанс 18.12):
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
echo GATES-S2-GROUPED-SPLIT-DONE
exit /b 0