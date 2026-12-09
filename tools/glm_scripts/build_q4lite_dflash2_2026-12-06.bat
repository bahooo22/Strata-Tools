@echo off
rem build_q4lite_dflash2_2026-12-06.bat - q4_lite geometry build of the feat/dflash2-qwen4 worktree (DFlash2 Qwen4 port).
setlocal
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul
set PATH=F:\CUDA\cuda-13.3\bin;%PATH%
set CMAKE=C:\Projects\Strata-3060Ti\engine\terminal\.venv\Lib\site-packages\cmake\data\bin\cmake.exe
set NINJA=C:\Projects\Strata-3060Ti\engine\terminal\.venv\Scripts\ninja.exe
%CMAKE% -S C:\Projects\Strata-3060Ti\tmp\wt-dflash2-q4\engine -B G:\tmp\build-q4lite-df2 -G Ninja ^
 -DCMAKE_CUDA_ARCHITECTURES=86 -DCMAKE_CUDA_COMPILER=F:/CUDA/cuda-13.3/bin/nvcc.exe -DCMAKE_MAKE_PROGRAM="%NINJA%" ^
 -DCMAKE_BUILD_TYPE=Release -DSTRATA_GEOMETRY=q4_lite -DSTRATA_PORTABLE=ON -DSTRATA_ENABLE_CUDA=ON -DSTRATA_ENABLE_HIP=OFF -DSTRATA_ENABLE_SYCL=OFF ^
 -DSTRATA_BUILD_TESTS=OFF -DSTRATA_BUILD_HY4=OFF -DSTRATA_BUILD_INKLING=OFF -DSTRATA_BUILD_INKLING2=OFF -DSTRATA_BUILD_SPLIT=OFF ^
 -DSTRATA_BUILD_CONVERSATION_TESTS=OFF -DSTRATA_AMD_COMMUNITY_TUNING=ON -DSTRATA_EXPERIMENTAL_SM60=OFF ^
 -DSTRATA_HIP_GFX906=OFF -DSTRATA_KEEP_SYMBOLS=OFF -DSTRATA_NATIVE_EXPERTS=ON -DSTRATA_OWN_CPU_QUANT=ON ^
 -DSTRATA_PARITY_GFX1100_QSA_SCORES=OFF -DSTRATA_Q6K_EXPERTS=ON -DSTRATA_WERROR=OFF -DSTRATA_WINDOW_MAX_T=auto
if errorlevel 1 exit /b 5
%CMAKE% --build G:\tmp\build-q4lite-df2 -j 4
if errorlevel 1 exit /b 6
dir /b G:\tmp\build-q4lite-df2\strata.exe
exit /b 0
