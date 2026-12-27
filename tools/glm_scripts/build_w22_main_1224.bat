@echo off
rem Конфигурация и сборка strata.exe из main-дерева C:\Projects\Strata-3060Ti\engine (сеанс 24.12, картинки + W20-дефолты).
rem vcvars64 обязателен: без него CMake не находит cl, а nvcc берётся из F:\CUDA\cuda-13.3\bin (НЕ bin\x64).
rem Набор -D снят с CMakeCache.txt последней полной сборки F:\tmp\build-w13-up.
rem Ожидаемые коды: W22_RC=0 и W22-EXE со строкой размера; иначе см. F:\tmp\build-w22.log.
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
set PATH=F:\CUDA\cuda-13.3\bin;%PATH%
rem cudafe++ и ptxas пишут временные файлы в %TEMP%; когда диск E: заполнен, nvcc падает с
rem "ptxas fatal : Internal error: writing file" и "cudafe++ died with status 0xC0000409" - потому TEMP уводится на F:.
if not exist F:\tmp\nvcc-tmp mkdir F:\tmp\nvcc-tmp
set TMP=F:\tmp\nvcc-tmp
set TEMP=F:\tmp\nvcc-tmp
cmake -G Ninja -S C:\Projects\Strata-3060Ti\engine\engine -B F:\tmp\build-w22 -DSTRATA_GEOMETRY=q4_lite -DSTRATA_ENABLE_CUDA=ON -DSTRATA_BUILD_NEMOTRON=ON -DSTRATA_BUILD_NEMOCHONK=ON -DSTRATA_ENABLE_MOE_PROVIDER=ON -DSTRATA_BUILD_TESTS=OFF -DCMAKE_CUDA_ARCHITECTURES=86 -DCMAKE_BUILD_TYPE=Release
echo CFG_RC=%ERRORLEVEL%
if not "%ERRORLEVEL%"=="0" goto :fail
ninja -C F:\tmp\build-w22 -j 6 strata
echo BUILD_RC=%ERRORLEVEL%
if not "%ERRORLEVEL%"=="0" goto :fail
dir F:\tmp\build-w22\strata.exe | findstr strata.exe
echo W22_RC=0
exit /b 0
:fail
echo W22_RC=%ERRORLEVEL%
exit /b 1
