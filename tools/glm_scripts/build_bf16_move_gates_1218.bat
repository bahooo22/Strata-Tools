@echo off
rem Гейты переезда bf16 (сеанс 18.12): ninja strata x2 (пере-конфигурация cmake
rem + пересборка трёх переехавших TU), второй ninja "no work to do",
rem qsa_rows_bench --rows - сквозная связность движка (линковка + построчное
rem парити QSA decode/select ядер).
rem bf16_gemv_parity / native_bf16_parity в release-конфигурации недоступны
rem (STRATA_BUILD_TESTS=OFF / oracle-сборка) - принятый остаток.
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
echo GATES-BF16-MOVE-DONE
exit /b 0