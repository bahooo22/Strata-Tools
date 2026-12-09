@echo off
setlocal
set LIB=
set INCLUDE=
set LIBPATH=
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul
set PATH=F:\CUDA\cuda-13.3\bin;%PATH%
set CMAKE=C:\Projects\Strata-3060Ti\engine\terminal\.venv\Lib\site-packages\cmake\data\bin\cmake.exe
%CMAKE% --build G:\tmp\build-q4lite-df2 --target strata -j 4
if errorlevel 1 exit /b 6
dir /b G:\tmp\build-q4lite-df2\strata.exe
