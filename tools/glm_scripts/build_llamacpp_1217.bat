@echo off
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul
set PATH=C:\Projects\Strata-3060Ti\engine\terminal\.venv\Scripts;F:\CUDA\cuda-13.3\bin;%PATH%
set SRC=C:/Projects/Strata-3060Ti/tmp/llama-cpp
set BLD=F:/tmp/llama-build
if "%1"=="configure" (
  cmake -S %SRC% -B %BLD% -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_MAKE_PROGRAM=C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/ninja.exe -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=86 -DCMAKE_CUDA_COMPILER=F:/CUDA/cuda-13.3/bin/nvcc.exe -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=ON -DLLAMA_CURL=OFF -DCMAKE_CUDA_FLAGS="-IF:/CUDA/cuda-13.3-kit/include" || exit /b 1
  exit /b 0
)
if "%1"=="build" (
  cmake --build %BLD% --target llama-server -- -j 8
  exit /b %ERRORLEVEL%
)
exit /b 2
