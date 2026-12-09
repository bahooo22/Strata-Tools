rem АРХИВ: сборка эпохи 0.2.11–0.2.15 (пути engine-all/llama.cpp), не использовать. Актуальный сборщик —
rem build_strata_nommq_2026-11-19.ps1 (0.2.18, без MMQ). Оставлен как история.
@echo off
rem Build ik_llama.cpp (CUDA, sm_86) into Research\ik_llama.cpp\build-ik. Nothing goes to C:.
setlocal
set "VS_DIR=F:\Program Files\Microsoft Visual Studio\18\Professional"
set "CUDA_DIR=F:\CUDA\cuda-13.3"
set "IK_DIR=E:\eXample\Documents\Source\Github\Fork\Research\ik_llama.cpp"

call "%VS_DIR%\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b 1
set "PATH=%CUDA_DIR%\bin;E:\eXample\Documents\Source\Github\Fork\Strata\.venv\Scripts;%PATH%"
set "CMAKE=E:\eXample\Documents\Source\Github\Fork\Strata\.venv\Scripts\cmake.exe"
set "NINJA=E:\eXample\Documents\Source\Github\Fork\Strata\.venv\Scripts\ninja.exe"

cd /d "%IK_DIR%"
"%CMAKE%" -S . -B build-ik -G Ninja -DCMAKE_MAKE_PROGRAM="%NINJA%" -DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=ON ^
  -DCMAKE_CUDA_ARCHITECTURES=86 -DCMAKE_CUDA_COMPILER=%CUDA_DIR%\bin\nvcc.exe ^
  -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=ON -DLLAMA_BUILD_SERVER=ON -DLLAMA_CURL=OFF
if errorlevel 1 exit /b 2
"%CMAKE%" --build build-ik --target llama-server llama-cli -j 8
exit /b %errorlevel%
