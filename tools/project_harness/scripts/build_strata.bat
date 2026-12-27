@echo off
rem Build strata and strata-q36 for sm_86 (RTX 3060 Ti). Nothing is written to C:.
setlocal
set "VS_DIR=F:\Program Files\Microsoft Visual Studio\18\Professional"
set "CUDA_DIR=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3"
set "ROOT=%~dp0.."
set "STRATA_DIR=%ROOT%\..\engine"
set "LLAMA=%ROOT%\..\llama.cpp"

call "%VS_DIR%\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b 1
set "PATH=%CUDA_DIR%\bin\x64;%CUDA_DIR%\bin;%STRATA_DIR%\.venv\Scripts;%PATH%"
set "CMAKE=%STRATA_DIR%\.venv\Scripts\cmake.exe"
if not exist "%CMAKE%" set "CMAKE=cmake"

cd /d "%STRATA_DIR%"
"%CMAKE%" -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DSTRATA_ENABLE_CUDA=ON ^
  -DCMAKE_CUDA_ARCHITECTURES=86 -DCMAKE_CUDA_COMPILER=%CUDA_DIR%\bin\nvcc.exe ^
  -DSTRATA_BUILD_TESTS=OFF -DSTRATA_GGML_DIR="%LLAMA%"
if errorlevel 1 exit /b 2
"%CMAKE%" --build build --target strata strata-q36 -j 4
exit /b %errorlevel%
