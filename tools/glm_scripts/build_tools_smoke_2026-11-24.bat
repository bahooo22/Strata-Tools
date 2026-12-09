@echo off
setlocal
set "VENV=C:\Projects\Strata-3060Ti\engine\terminal\.venv"
set "VS_DIR=F:\Program Files\Microsoft Visual Studio\18\Professional"
set "CUDA_DIR=F:\CUDA\cuda-13.3"
set "CMAKE=%VENV%\Lib\site-packages\cmake\data\bin\cmake.exe"
call "%VS_DIR%\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b 1
set "PATH=%CUDA_DIR%\bin;%VENV%\Scripts;%PATH%"
"%CMAKE%" -S "C:\Projects\Strata-3060Ti\engine\engine" -B "F:\tmp\upstream-tools-build" -G Ninja ^
  -DCMAKE_MAKE_PROGRAM="%VENV%\Scripts\ninja.exe" -DCMAKE_CUDA_COMPILER="%CUDA_DIR%\bin\nvcc.exe" ^
  -DCMAKE_CUDA_ARCHITECTURES=86;89;120 -DSTRATA_ENABLE_CUDA=ON -DSTRATA_OWN_CPU_QUANT=ON ^
  -DCMAKE_BUILD_TYPE=Release -DSTRATA_BUILD_TESTS=ON
if errorlevel 1 exit /b 1
"%CMAKE%" --build "F:\tmp\upstream-tools-build" --target q36_metadata_test -j 4
if errorlevel 1 exit /b 1
"F:\tmp\upstream-tools-build\q36_metadata_test.exe"
exit /b %errorlevel%
