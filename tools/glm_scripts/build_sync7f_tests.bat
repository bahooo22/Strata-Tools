@echo off
rem Сборка 4 parity-тестов из build-sync7f в окружении vcvars64.
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul
"C:\Projects\Strata-3060Ti\engine\terminal\.venv\Lib\site-packages\cmake\data\bin\cmake.exe" --build G:\tmp\build-sync7f --target gemm_w16_parity iq_multi_parity native_expert_down_ref_test native_grouped_parity -j 4
echo RC=%ERRORLEVEL%
