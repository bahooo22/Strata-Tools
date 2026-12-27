@echo off
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul
set SRC=C:/Projects/Strata-3060Ti/tmp/llama-cpp
set BLD=C:/Projects/Strata-3060Ti/tmp/llama-build-cpu
if "%1"=="configure" (
  cmake -S %SRC% -B %BLD% -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_MAKE_PROGRAM=C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/ninja.exe -DGGML_CUDA=OFF -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=ON -DLLAMA_BUILD_TOOLS=ON -DGGML_NATIVE=ON || exit /b 1
  exit /b 0
)
if "%1"=="build" (
  cmake --build %BLD% --target llama-debug llama-cli llama-tokenize -- -j 8
  exit /b %ERRORLEVEL%
)
exit /b 2
