rem АРХИВ: сборка эпохи 0.2.11–0.2.15 (пути engine-all/llama.cpp), не использовать. Актуальный сборщик —
rem build_strata_nommq_2026-11-19.ps1 (0.2.18, без MMQ). Оставлен как история.
@echo off
rem Compile-check the two MSVC fixes (flag_order_test.cu, gemm_w16_parity.cu) before the full rebuild.
setlocal
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b 1
set "PATH=F:\CUDA\cuda-13.3\bin;%PATH%"
set "CMAKE=C:\Projects\Strata-3060Ti\engine\.venv\Lib\site-packages\cmake\data\bin\cmake.exe"
set "BD=C:\Projects\Strata-3060Ti\engine-kit-kitall\build-kit"
set "LOG=E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-11_session\build-kit-fix-check.log"
"%CMAKE%" --build "%BD%" --target flag_order_test gemm_w16_parity -j 2 > "%LOG%" 2>&1
exit /b %errorlevel%
