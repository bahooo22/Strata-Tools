@echo off
rem Сборка llama-server из АПСТРИМ-ветки upstream/master (worktree G:\Research\llama\upstream)
rem для сравнительного прогона с сеткой Strata. Наш форк не трогается.
setlocal
set "SRC=G:\Research\llama\upstream"
set "BUILD=G:\Research\llama\build-upstream"
set "VENV=C:\Projects\Strata-3060Ti\engine\.venv"
set "VS_DIR=F:\Program Files\Microsoft Visual Studio\18\Professional"
set "CUDA_DIR=F:\CUDA\cuda-13.3"
set "CMAKE=%VENV%\Lib\site-packages\cmake\data\bin\cmake.exe"

call "%VS_DIR%\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b 1
set "PATH=%CUDA_DIR%\bin;%VENV%\Scripts;%PATH%"

"%CMAKE%" -S "%SRC%" -B "%BUILD%" -G Ninja -DCMAKE_BUILD_TYPE=Release ^
  -DCMAKE_MAKE_PROGRAM="%VENV%\Scripts\ninja.exe" ^
  -DCMAKE_CUDA_COMPILER="%CUDA_DIR%\bin\nvcc.exe" ^
  -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=86 -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF ^
  -DCMAKE_CUDA_FLAGS="-IF:/CUDA/cuda-13.3-kit/include" -DCUDA_nvml_LIBRARY=F:/CUDA/cuda-13.3-kit/lib/x64/nvml.lib
if errorlevel 1 exit /b 2

"%CMAKE%" --build "%BUILD%" --target llama-server -j 4
exit /b %errorlevel%
