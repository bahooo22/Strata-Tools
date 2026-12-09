rem АРХИВ: сборка эпохи 0.2.11–0.2.15 (пути engine-all/llama.cpp), не использовать. Актуальный сборщик —
rem build_strata_nommq_2026-11-19.ps1 (0.2.18, без MMQ). Оставлен как история.
@echo off
rem Build the kit-all test targets with the MSVC environment (plain cmake from Git Bash loses
rem the MSVC include paths: cstdint not found). Used once for the 4.1 parity gate.
setlocal
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b 1
set "PATH=F:\CUDA\cuda-13.3\bin;%PATH%"
"C:\Projects\Strata-3060Ti\engine\.venv\Lib\site-packages\cmake\data\bin\cmake.exe" --build "C:\Projects\Strata-3060Ti\engine-kit-kitall\build-kit" -j 4
exit /b %errorlevel%
