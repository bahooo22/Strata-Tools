@echo off
rem Мерж-гейты 2 (сеанс 19.12): по образцу slice_gates_tree_verify_c6_1218 (рефакторинг),
rem исходник - worktree wt-merge-1218, сборка F:\tmp\build-merge-1218.
rem Ожидаемые коды: QSA_RC=0 (построчное парити QSA decode/select), BENCH_RC=0 (сборка),
rem ATTN_RC=0 (dflash2_attn_bench 20 2047, checksum reference), CFG_RC=0 (q4lite configure).
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
cd /d F:\tmp\build-merge-1218
set PATH=F:\CUDA\cuda-13.3\bin;%PATH%
ninja qsa_rows_bench
echo QSA_BENCH_RC=%ERRORLEVEL%
qsa_rows_bench.exe --rows
echo QSA_RC=%ERRORLEVEL%
ninja dflash2_attn_bench
echo BENCH_RC=%ERRORLEVEL%
dflash2_attn_bench.exe 20 2047
echo ATTN_RC=%ERRORLEVEL%
cmake -G Ninja -S C:\Projects\Strata-3060Ti\tmp\wt-merge-1218\engine\src\q4lite -B F:\tmp\q4lite-cfg-merge-1219 -DQ4LITE_CUDA_ARCH=86
echo CFG_RC=%ERRORLEVEL%
echo GATES2-MERGE-DONE
exit /b 0