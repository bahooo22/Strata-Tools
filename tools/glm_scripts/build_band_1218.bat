@echo off
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >/dev/null
cd /d F:\tmp\build-nemotron-1217
ninja strata
exit /b %ERRORLEVEL%
