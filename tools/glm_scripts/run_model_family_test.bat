@echo off
rem Собирает и запускает tests/core/model_family_test.cpp (чистый C++, без CUDA и без модели):
rem страж архитектуры, геометрия и таблица раскладки на синтетических GGUF.
rem Кэш build/ перестраивается с тестами и возвращается к STRATA_BUILD_TESTS=OFF в конце.
setlocal
set "VS_DIR=F:\Program Files\Microsoft Visual Studio\18\Professional"
set "CUDA_DIR=F:\CUDA\cuda-13.3"
set "STRATA_DIR=E:\eXample\Documents\Source\Github\Fork\Strata"

call "%VS_DIR%\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 exit /b 1
set "PATH=%CUDA_DIR%\bin;%STRATA_DIR%\.venv\Scripts;%PATH%"
set "CMAKE=%STRATA_DIR%\.venv\Scripts\cmake.exe"
if not exist "%CMAKE%" set "CMAKE=cmake"

cd /d "%STRATA_DIR%"
"%CMAKE%" -S . -B build -DSTRATA_BUILD_TESTS=ON >nul || exit /b 2
"%CMAKE%" --build build --target model_family_test -j 4 || exit /b 3
build\tests\core\model_family_test.exe
set "RC=%errorlevel%"
"%CMAKE%" -S . -B build -DSTRATA_BUILD_TESTS=OFF >nul
exit /b %RC%
