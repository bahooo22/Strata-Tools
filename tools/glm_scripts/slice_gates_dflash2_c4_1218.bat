@echo off
rem Гейты резки dflash2/verify_kernels.cu (C4, сеанс 18.12): повторный ninja strata
rem ( TU теперь 105 строк + 30 .cuh include), второй ninja (no work to do),
rem сборка и запуск dflash2_attn_bench (тайминг внимания на случайных K/V),
rem конфигурация q4lite (список источников разрешается; .cuh части лежат рядом).
rem Ожидаемые коды: STRATA_RC=0, STRATA2_RC=0, BENCH_RC=0, ATTN_RC=0, CFG_RC=0.
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
cd /d F:\tmp\build-nemotron-1217
set PATH=F:\CUDA\cuda-13.3\bin\x64;%PATH%
ninja strata
echo STRATA_RC=%ERRORLEVEL%
ninja strata
echo STRATA2_RC=%ERRORLEVEL%
ninja dflash2_attn_bench
echo BENCH_RC=%ERRORLEVEL%
dflash2_attn_bench.exe 20 2047
echo ATTN_RC=%ERRORLEVEL%
cmake -G Ninja -S C:\Projects\Strata-3060Ti\tmp\wt-nemotron-1217\engine\src\q4lite -B F:\tmp\q4lite-cfg-1218 -DQ4LITE_CUDA_ARCH=86
echo CFG_RC=%ERRORLEVEL%
exit /b 0