@echo off
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat"
set CMAKE=C:\Projects\Strata-3060Ti\engine\terminal\.venv\Lib\site-packages\cmake\data\bin\cmake.exe
"%CMAKE%" --build G:\tmp\build-q4auto --target strata strata-q36 -j 4
echo RC=%ERRORLEVEL%
