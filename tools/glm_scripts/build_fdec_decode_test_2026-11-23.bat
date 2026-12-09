@echo off
setlocal
set "VENV=C:\Projects\Strata-3060Ti\engine\terminal\.venv"
set "VS_DIR=F:\Program Files\Microsoft Visual Studio\18\Professional"
set "CUDA_DIR=F:\CUDA\cuda-13.3"
set "CMAKE=%VENV%\Lib\site-packages\cmake\data\bin\cmake.exe"
call "%VS_DIR%\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b 1
set "PATH=%CUDA_DIR%\bin;%VENV%\Scripts;%PATH%"
"%CMAKE%" -S "C:\Projects\Strata-3060Ti\engine\engine" -B "F:\tmp\sync0218-build-strata" -G Ninja ^
  -DCMAKE_MAKE_PROGRAM="%VENV%\Scripts\ninja.exe" -DCMAKE_CUDA_COMPILER="%CUDA_DIR%\bin\nvcc.exe" -DSTRATA_BUILD_TESTS=ON
if errorlevel 1 exit /b 1
"%CMAKE%" --build "F:\tmp\sync0218-build-strata" --target strata-q36 fdec_decode_golden -j 4
if errorlevel 1 exit /b 1
"F:\tmp\sync0218-build-strata\fdec_decode_golden.exe"
set RC=%errorlevel%
"%CMAKE%" -S "C:\Projects\Strata-3060Ti\engine\engine" -B "F:\tmp\sync0218-build-strata" -DSTRATA_BUILD_TESTS=OFF > /dev/null
exit /b %RC%
