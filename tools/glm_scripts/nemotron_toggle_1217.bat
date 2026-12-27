@echo off
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul
cmake -S C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine -B F:/tmp/build-nemotron-1217 -DSTRATA_BUILD_NEMOTRON=%1 || exit /b 1
cmake --build F:/tmp/build-nemotron-1217 --target strata -- -j 8
exit /b %ERRORLEVEL%
