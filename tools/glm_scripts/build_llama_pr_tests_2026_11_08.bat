rem АРХИВ: сборка эпохи 0.2.11–0.2.15 (пути engine-all/llama.cpp), не использовать. Актуальный сборщик —
rem build_strata_nommq_2026-11-19.ps1 (0.2.18, без MMQ). Оставлен как история.
@echo off
rem Сборка llama с тестами: MSVC 14.51 (VS18 на F:), Ninja, CUDA 13.3, sm_86.
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul
set CM=C:\Projects\Strata-3060Ti\engine\.venv\Lib\site-packages\cmake\data\bin\cmake.exe
set NJ=C:\Projects\Strata-3060Ti\engine\.venv\Scripts\ninja.exe
set SRC=E:\tmp\verify-llama-pr
set BUILD=%SRC%\build

"%CM%" -S "%SRC%" -B "%BUILD%" -G Ninja -DCMAKE_MAKE_PROGRAM="%NJ%" -DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=ON -DLLAMA_BUILD_TESTS=ON -DLLAMA_CURL=OFF -DCMAKE_CUDA_ARCHITECTURES=86 -DCMAKE_CUDA_COMPILER=F:/CUDA/cuda-13.3/bin/nvcc.exe
echo configure_rc=%errorlevel%
"%CM%" --build "%BUILD%" -j 3
echo build_rc=%errorlevel%
