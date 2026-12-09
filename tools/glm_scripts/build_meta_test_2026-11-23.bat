@echo off
setlocal
set "VENV=C:\Projects\Strata-3060Ti\engine\terminal\.venv"
set "VS_DIR=F:\Program Files\Microsoft Visual Studio\18\Professional"
set "CUDA_DIR=F:\CUDA\cuda-13.3"
set "CMAKE=%VENV%\Lib\site-packages\cmake\data\bin\cmake.exe"
call "%VS_DIR%\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b 1
set "PATH=%CUDA_DIR%\bin;%VENV%\Scripts;%PATH%"
"%CMAKE%" --build "F:\tmp\sync0218-build-strata" --target q36_metadata_test -j 4
if errorlevel 1 exit /b 1
"F:\tmp\sync0218-build-strata\q36_metadata_test.exe"
exit /b %errorlevel%
