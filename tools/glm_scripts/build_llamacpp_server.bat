@echo off
rem Build llama-server (CUDA, sm_86) from Strata's third_party/llama.cpp.
rem Nothing is written to C:.
setlocal
set "VS_DIR=F:\Program Files\Microsoft Visual Studio\18\Professional"
set "CUDA_DIR=F:\CUDA\cuda-13.3"
set "SRC=E:\eXample\Documents\Source\Github\Fork\Strata\third_party\llama.cpp"
set "VENV=E:\eXample\Documents\Source\Github\Fork\Strata\.venv\Scripts"

call "%VS_DIR%\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b 1
set "PATH=%CUDA_DIR%\bin;%VENV%;%PATH%"
cd /d "%SRC%"

cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release ^
  -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=86 ^
  -DCMAKE_CUDA_COMPILER=%CUDA_DIR%\bin\nvcc.exe ^
  -DLLAMA_BUILD_SERVER=ON -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF ^
  -DLLAMA_CURL=OFF
if errorlevel 1 exit /b 2
cmake --build build --target llama-server llama-cli -j 4
exit /b %errorlevel%
