@echo off
rem Гейты резки sampler.cu (C9, сеанс 18.12): ninja strata x2 (пересборка TU
rem sampler.cu из 8 .cuh частей + линковка), второй ninja "no work to do",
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
echo GATES-SAMPLER-SPLIT-DONE
exit /b 0