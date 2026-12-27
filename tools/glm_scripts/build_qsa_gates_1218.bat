@echo off
rem Гейт переезда qsa (C2-move) для сеанса 18.12: повторный ninja strata + сборка
rem и запуск qsa_rows_bench --rows (построчное парити QSA decode/select ядер:
rem exit 0 = bit-identical, 77 = нет GPU, 1 = провал парити).
rem qsa_select_long_parity конфигурируется только при STRATA_EXPERIMENTAL_SM60=ON
rem (cmake:180), в release-конфигурации (STRATA_BUILD_TESTS=OFF) недоступен.
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
cd /d F:\tmp\build-nemotron-1217
set PATH=F:\CUDA\cuda-13.3\bin\x64;%PATH%
ninja strata
ninja qsa_rows_bench
qsa_rows_bench.exe --rows
echo GATES_RC=%ERRORLEVEL%
exit /b %ERRORLEVEL%