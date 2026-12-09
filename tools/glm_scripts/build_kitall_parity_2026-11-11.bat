rem АРХИВ: сборка эпохи 0.2.11–0.2.15 (пути engine-all/llama.cpp), не использовать. Актуальный сборщик —
rem build_strata_nommq_2026-11-19.ps1 (0.2.18, без MMQ). Оставлен как история.
@echo off
rem Build the kit-all parity targets for the 4.1 gate with a real MSVC environment.
rem The kit tree was configured with STRATA_BUILD_TESTS=OFF (a shipping build); tests need ON.
setlocal
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b 1
set "PATH=F:\CUDA\cuda-13.3\bin;%PATH%"
set "CMAKE=C:\Projects\Strata-3060Ti\engine\.venv\Lib\site-packages\cmake\data\bin\cmake.exe"
set "SRC=C:\Projects\Strata-3060Ti\engine-kit-kitall"
set "BD=%SRC%\build-kit"
set "LOG=E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-11_session\build-kit-tests.log"
"%CMAKE%" -S "%SRC%" -B "%BD%" -DSTRATA_BUILD_TESTS=ON > "%LOG%" 2>&1
if errorlevel 1 exit /b 1
"%CMAKE%" --build "%BD%" --target native_expert_parity native_dense_parity native_dense_types_parity nvfp4_avx512_parity expert_parity iq_avx1_parity q8k_quant_parity q2_bitplane_parity -j 4 >> "%LOG%" 2>&1
exit /b %errorlevel%
