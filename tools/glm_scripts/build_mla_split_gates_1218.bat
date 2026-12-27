@echo off
rem Гейты резки mla_latent_attn.cu на три .cuh части (сеанс 18.12): в этой сборке
rem STRATA_BUILD_HY4_FLASH=OFF - TU не компилируется ninja, поэтому мерка
rem компиляции - отдельный nvcc -c входного .cu с частями (sm_86, -std=c++17),
rem плюс ninja strata x2 как sanity (пере-конфигурация не ожидается).
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
set PATH=F:\CUDA\cuda-13.3\bin;%PATH%
cd /d F:\tmp\build-nemotron-1217
nvcc -std=c++17 -I C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine/include --generate-code arch=compute_86,code=sm_86 -c C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine/src/kernels/cuda/mla/mla_latent_attn.cu -o mla_split_check.obj
echo NVCC_RC=%ERRORLEVEL%
ninja strata
echo STRATA_RC=%ERRORLEVEL%
ninja strata
echo STRATA2_RC=%ERRORLEVEL%
echo GATES-MLA-SPLIT-DONE
exit /b 0