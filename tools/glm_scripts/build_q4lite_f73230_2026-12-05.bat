@echo off
setlocal
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul
set PATH=F:\CUDA\cuda-13.3\bin;%PATH%
set CMAKE=C:\Projects\Strata-3060Ti\engine\terminal\.venv\Lib\site-packages\cmake\data\bin\cmake.exe
set NINJA=C:\Projects\Strata-3060Ti\engine\terminal\.venv\Scripts\ninja.exe
%CMAKE% -S C:\Projects\Strata-3060Ti\tmp\wt-f73230dbd\engine\src\q4lite -B G:\tmp\build-f73230-q4lite -G Ninja -DCMAKE_CUDA_ARCHITECTURES=86 -DCMAKE_CUDA_COMPILER=F:/CUDA/cuda-13.3/bin/nvcc.exe -DCMAKE_MAKE_PROGRAM="%NINJA%"
if errorlevel 1 exit /b 5
%CMAKE% --build G:\tmp\build-f73230-q4lite -j 4
if errorlevel 1 exit /b 6
dir /b G:\tmp\build-f73230-q4lite\*.exe
exit /b 0
