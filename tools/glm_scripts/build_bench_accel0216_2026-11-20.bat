@echo off
rem Инкрементальная сборка prefill_expert_paths_bench в тестовом каталоге sync0218-build-strata (STRATA_BUILD_TESTS=ON,
rem дерево C:\Projects\Strata-3060Ti\engine). Нужна после правки iq_kernels.cu (ветка down IQ4_XS в native_expert_i8).
setlocal
set "VENV=C:\Projects\Strata-3060Ti\engine\.venv"
set "VS_DIR=F:\Program Files\Microsoft Visual Studio\18\Professional"
set "CUDA_DIR=F:\CUDA\cuda-13.3"
set "CMAKE=%VENV%\Lib\site-packages\cmake\data\bin\cmake.exe"

call "%VS_DIR%\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b 1
set "PATH=%CUDA_DIR%\bin;%VENV%\Scripts;%PATH%"

"%CMAKE%" --build "F:\tmp\sync0218-build-strata" --target prefill_expert_paths_bench -j 6
exit /b %errorlevel%
