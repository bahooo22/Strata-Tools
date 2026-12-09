@echo off
rem Инкрементальная сборка strata-q36 из C:\Projects\Strata-3060Ti\engine в F:\tmp\sync0218-build-strata
rem (та же сборка 0.2.18+наши, что дала pp 899,9/901,7) после правки q36_fa.cuh (FA v2: 16x32, mx/lsum-слоты).
setlocal
set "VENV=C:\Projects\Strata-3060Ti\engine\terminal\.venv"
set "VS_DIR=F:\Program Files\Microsoft Visual Studio\18\Professional"
set "CUDA_DIR=F:\CUDA\cuda-13.3"
set "CMAKE=%VENV%\Lib\site-packages\cmake\data\bin\cmake.exe"
call "%VS_DIR%\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b 1
set "PATH=%CUDA_DIR%\bin;%VENV%\Scripts;%PATH%"
rem CMakeCache хранит старые пути venv (engine\.venv) — переконфигурируем с новыми
"%CMAKE%" -S "C:\Projects\Strata-3060Ti\engine\engine" -B "F:\tmp\sync0218-build-strata" -G Ninja ^
  -DCMAKE_MAKE_PROGRAM="%VENV%\Scripts\ninja.exe" -DCMAKE_CUDA_COMPILER="%CUDA_DIR%\bin\nvcc.exe"
if errorlevel 1 exit /b 1
"%CMAKE%" --build "F:\tmp\sync0218-build-strata" --target strata-q36 -j 4
exit /b %errorlevel%
