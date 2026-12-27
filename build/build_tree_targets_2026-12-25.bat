@echo off
rem Универсальная сборка Strata: bat TREE BUILD_DIR GEOMETRY TARGET1 [TARGET2 [TARGET3]]
rem Ловушки тулчейна (проверено 25.12):
rem  1) call vcvarsall.bat x64 >nul НЕ выставляет INCLUDE -> fatal error C1083 cstddef; перенаправления не делать.
rem  2) CMAKE_CUDA_COMPILER и PATH должны указывать в ОДИН CUDA, иначе nvcc: cicc died with status 0xC0000142
rem  3) %* в cmd игнорирует shift - цели разбираются явными слотами %~4..%~6.
setlocal
set TREE=%~1
set BLD=%~2
set GEO=%~3
set T1=%~4
set T2=%~5
set T3=%~6

call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvarsall.bat" x64
set "PATH=F:\CUDA\cuda-13.3\bin;F:\CUDA\cuda-13.3\bin\x64;%PATH%"
set "TMP=F:\tmp"
set "TEMP=F:\tmp"

cmake -S "%TREE%" -B "%BLD%" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=86 -DCMAKE_CUDA_COMPILER=F:\CUDA\cuda-13.3\bin\nvcc.exe -DSTRATA_ENABLE_CUDA=ON -DSTRATA_GEOMETRY=%GEO% -DSTRATA_NATIVE_EXPERTS=ON -DSTRATA_Q4S=ON -DSTRATA_Q6K_EXPERTS=ON -DSTRATA_OWN_CPU_QUANT=ON -DSTRATA_BUILD_TESTS=OFF
if errorlevel 1 (echo CFG_RC=%errorlevel% & exit /b 1)
echo CFG_OK

if not defined T1 (echo ALL_OK & exit /b 0)
cmake --build "%BLD%" --target %T1% -j 3
if errorlevel 1 (echo BUILD_%T1%_RC=%errorlevel% & exit /b 1)
echo BUILD_%T1%_OK

if not defined T2 (echo ALL_OK & exit /b 0)
cmake --build "%BLD%" --target %T2% -j 3
if errorlevel 1 (echo BUILD_%T2%_RC=%errorlevel% & exit /b 1)
echo BUILD_%T2%_OK

if not defined T3 (echo ALL_OK & exit /b 0)
cmake --build "%BLD%" --target %T3% -j 3
if errorlevel 1 (echo BUILD_%T3%_RC=%errorlevel% & exit /b 1)
echo BUILD_%T3%_OK
echo ALL_OK
