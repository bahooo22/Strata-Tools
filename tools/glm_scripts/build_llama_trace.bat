rem АРХИВ: сборка эпохи 0.2.11–0.2.15 (пути engine-all/llama.cpp), не использовать. Актуальный сборщик —
rem build_strata_nommq_2026-11-19.ps1 (0.2.18, без MMQ). Оставлен как история.
@echo off
rem Полная сборка llama-server с трассировкой H2D (GGML_MOE_TRACE) в build-trace.
setlocal
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat"
cd /d "E:\eXample\Documents\Source\Github\Strata-3060Ti\engine\third_party\llama.cpp"
if exist build-trace rmdir /s /q build-trace
set CMAKE="E:\eXample\Documents\Source\Github\Strata-3060Ti\engine\.venv\Lib\site-packages\cmake\data\bin\cmake.exe"
%CMAKE% -S . -B build-trace -G Ninja -DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=ON ^
  -DCMAKE_CUDA_ARCHITECTURES=86 -DGGML_NATIVE=ON -DLLAMA_CURL=OFF ^
  -DCMAKE_CUDA_COMPILER=F:/CUDA/cuda-13.3/bin/nvcc.exe ^
  -DCMAKE_MAKE_PROGRAM=E:/eXample/Documents/Source/Github/Strata-3060Ti/engine/.venv/Scripts/ninja.exe ^
  >> E:\tmp\llama_cfg2.log 2>&1
%CMAKE% --build build-trace --target llama-server -j 8 >> E:\tmp\llama_cfg2.log 2>&1
echo rc=%errorlevel%
