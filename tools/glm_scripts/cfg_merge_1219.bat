@echo off
rem Конфигурация мерж-сборки (сеанс 19.12): исходник — worktree wt-merge-1218,
rem геометрия q4_lite, CUDA arch 86, nvcc из F:\CUDA\cuda-13.3\bin (НЕ bin\x64).
rem Ожидаемые коды: CFG_RC=0 - конфигурация прошла; CFG_RC!=0 - см. cfg.log (Cannot find source file).
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
set PATH=F:\CUDA\cuda-13.3\bin;%PATH%
cmake -G Ninja -S C:\Projects\Strata-3060Ti\tmp\wt-merge-1218\engine -B F:\tmp\build-merge-1218 -DSTRATA_GEOMETRY=q4_lite -DSTRATA_ENABLE_CUDA=ON -DSTRATA_BUILD_NEMOTRON=ON -DSTRATA_BUILD_TESTS=OFF -DCMAKE_CUDA_ARCHITECTURES=86 -DCMAKE_BUILD_TYPE=Release
echo CFG_RC=%ERRORLEVEL%
exit /b %ERRORLEVEL%