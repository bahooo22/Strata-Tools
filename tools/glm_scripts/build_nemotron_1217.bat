@echo off
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul
set PATH=C:\Projects\Strata-3060Ti\engine\terminal\.venv\Scripts;F:\CUDA\cuda-13.3\bin;%PATH%
set SRC=C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine
set BLD=F:/tmp/build-nemotron-1217
if "%1"=="configure" (
  cmake -S %SRC% -B %BLD% -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_MAKE_PROGRAM=C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/ninja.exe -DCMAKE_CUDA_ARCHITECTURES=86 -DCMAKE_CUDA_COMPILER=F:/CUDA/cuda-13.3/bin/nvcc.exe -DSTRATA_AMD_COMMUNITY_TUNING=ON -DSTRATA_BUILD_CONVERSATION_TESTS=OFF -DSTRATA_BUILD_HY4=OFF -DSTRATA_BUILD_HY4_FLASH=OFF -DSTRATA_BUILD_INKLING=OFF -DSTRATA_BUILD_INKLING2=OFF -DSTRATA_BUILD_LING32=OFF -DSTRATA_BUILD_SPLIT=OFF -DSTRATA_BUILD_NEMOTRON=ON -DSTRATA_BUILD_TESTS=OFF -DSTRATA_ENABLE_CUDA=ON -DSTRATA_ENABLE_HIP=OFF -DSTRATA_ENABLE_SYCL=OFF -DSTRATA_EXPERIMENTAL_SM60=OFF -DSTRATA_GEOMETRY=q4_lite -DSTRATA_HIP_GFX906=OFF -DSTRATA_KEEP_SYMBOLS=OFF -DSTRATA_NATIVE_EXPERTS=ON -DSTRATA_OWN_CPU_QUANT=ON -DSTRATA_PARITY_GFX1100_QSA_SCORES=OFF -DSTRATA_PORTABLE=ON -DSTRATA_Q6K_EXPERTS=ON -DSTRATA_WERROR=OFF -DSTRATA_WINDOW_MAX_T=auto || exit /b 1
  exit /b 0
)
if "%1"=="build" (
  cmake --build %BLD% --target strata strata-q36 -- -j 8
  exit /b %ERRORLEVEL%
)
if "%1"=="testcfg" (
  cmake -S %SRC% -B %BLD% -DCMAKE_BUILD_TYPE=Release -DSTRATA_BUILD_TESTS=ON || exit /b 1
  exit /b 0
)
if "%1"=="testbuild" (
  cmake --build %BLD% --target gemm_w16_parity iq_multi_parity native_expert_down_ref_test native_grouped_parity -- -j 8
  exit /b %ERRORLEVEL%
)
exit /b 2
