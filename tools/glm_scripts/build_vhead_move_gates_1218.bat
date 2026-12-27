@echo off
rem Гейты переезда vhead_bitplane.cu + vhead_bitplane_r9700.cuh в vhead/ (сеанс 18.12):
rem сборка q4_lite компилирует этот TU (он в target_sources без гвардов), поэтому
rem ninja strata x2 (пере-конфигурация cmake с новым путём + пересборка TU + линковка) и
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
echo GATES-VHEAD-MOVE-DONE
exit /b 0