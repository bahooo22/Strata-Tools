@echo off
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
if errorlevel 1 exit /b 2
"C:\Projects\Strata-3060Ti\engine\terminal\.venv\Lib\site-packages\cmake\data\bin\cmake.exe" -S "F:\tmp\expert-types\engine" -B "F:\tmp\expert-types-build-hip" -G Ninja -DCMAKE_MAKE_PROGRAM="C:\Projects\Strata-3060Ti\engine\terminal\.venv\Scripts\ninja.exe" -DSTRATA_ENABLE_HIP=ON -DSTRATA_ENABLE_CUDA=OFF -DSTRATA_BUILD_TESTS=ON -DCMAKE_HIP_ARCHITECTURES=gfx1100
exit /b %ERRORLEVEL%
