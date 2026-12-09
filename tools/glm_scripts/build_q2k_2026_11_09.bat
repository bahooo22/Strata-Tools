@echo off
rem Сборка worktree q4k-down-experts-upstream с патчем Q2_K (fmt 10) для PR #5595.
rem Флаги как у боевой сборки: Release, sm_86, тесты OFF, Ninja.
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul
set "PATH=F:\CUDA\cuda-13.3\bin;%PATH%"
set "CMAKE=C:\Projects\Strata-3060Ti\engine\.venv\Scripts\cmake.exe"
set "SRC=E:\tmp\engine-q4k-up"
set "BD=%SRC%\build-q2k"
"%CMAKE%" -S "%SRC%" -B "%BD%" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=86 ^
  -DSTRATA_BUILD_TESTS=OFF -DSTRATA_GGML_DIR=C:/Projects/Strata-3060Ti/llama.cpp ^
  -DSTRATA_ENABLE_CUDA=ON -DSTRATA_NATIVE_EXPERTS=ON -DSTRATA_MMQ_KQUANTS=ON -DSTRATA_MMQ_TQ_OVERLAY=ON ^
  -DCMAKE_MAKE_PROGRAM=C:/Projects/Strata-3060Ti/engine/.venv/Scripts/ninja.exe
if errorlevel 1 exit /b 1
"%CMAKE%" --build "%BD%" --target strata-q36 -j 4
exit /b %errorlevel%
