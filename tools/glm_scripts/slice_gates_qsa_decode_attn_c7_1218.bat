@echo off
rem Гейты резки qsa/qsa_decode_attn.cu (C7, сеанс 18.12): ninja strata (TU теперь
rem 54 строки + 19 .cuh include), второй ninja (no work to do), сборка и запуск
rem qsa_rows_bench --rows (построчное парити QSA decode/select ядер: exit 0 =
rem bit-identical, 77 = нет GPU, 1 = провал парити), конфигурация q4lite
rem (список источников разрешается; .cuh части лежат рядом).
rem Ожидаемые коды: STRATA_RC=0, STRATA2_RC=0, ROWS_RC=0, CFG_RC=0.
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
cmake -G Ninja -S C:\Projects\Strata-3060Ti\tmp\wt-nemotron-1217\engine\src\q4lite -B F:\tmp\q4lite-cfg-c7-1218 -DQ4LITE_CUDA_ARCH=86
echo CFG_RC=%ERRORLEVEL%
echo GATES-C7-DONE
exit /b 0