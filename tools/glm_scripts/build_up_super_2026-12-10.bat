@echo off
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat"
set CMAKE=C:\Projects\Strata-3060Ti\engine\terminal\.venv\Lib\site-packages\cmake\data\bin\cmake.exe
"%CMAKE%" -S C:\Projects\Strata-3060Ti\tmp\wt-up-super2\engine -B G:\tmp\build-up-super -G Ninja ^
 -DCMAKE_MAKE_PROGRAM=C:\Projects\Strata-3060Ti\engine\terminal\.venv\Scripts\ninja.exe ^
 -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=86 -DSTRATA_ENABLE_CUDA=ON -DSTRATA_WERROR=OFF
if errorlevel 1 ( echo CONFIGURE_FAILED & exit /b 1 )
"%CMAKE%" --build G:\tmp\build-up-super --target strata_qwen35 -j 4
echo RC=%ERRORLEVEL%
