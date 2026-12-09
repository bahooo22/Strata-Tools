@echo off
rem Сборка движка с патчем heretic-q4k-down (X(12) в STRATA_D_FMTS) в изолированном worktree engine-q4kd.
rem Опции те же, что у рабочего engine/build-verify.bat: тулчейн и venv берутся из основного engine.
setlocal
set "ENGINE=C:\Projects\Strata-3060Ti\engine-q4kd"
set "VENV=C:\Projects\Strata-3060Ti\engine\.venv"
set "LLAMA=C:\Projects\Strata-3060Ti\llama.cpp"
set "VS_DIR=F:\Program Files\Microsoft Visual Studio\18\Professional"
set "CUDA_DIR=F:\CUDA\cuda-13.3"
set "LOG=E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session\build-q4kd.log"

call "%VS_DIR%\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b 1
set "PATH=%CUDA_DIR%\bin;%VENV%\Scripts;%PATH%"
set "CMAKE=%VENV%\Lib\site-packages\cmake\data\bin\cmake.exe"
if not exist "%CMAKE%" set "CMAKE=%VENV%\Scripts\cmake.exe"

"%CMAKE%" -S "%ENGINE%" -B "%ENGINE%\build" -G Ninja -DCMAKE_BUILD_TYPE=Release ^
  -DSTRATA_ENABLE_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=86 ^
  -DCMAKE_CUDA_COMPILER=%CUDA_DIR%\bin\nvcc.exe ^
  -DSTRATA_BUILD_TESTS=OFF -DSTRATA_GGML_DIR="%LLAMA%"
if errorlevel 1 exit /b 2
"%CMAKE%" --build "%ENGINE%\build" --target strata-q36 -j 4
if errorlevel 1 exit /b 3
"%CMAKE%" --build "%ENGINE%\build" --target strata -j 4
exit /b %errorlevel%
