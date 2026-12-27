@echo off
rem Гейты переезда mla_latent_attn.cu + двух .inc спутников в mla/ (сеанс 18.12):
rem в этой сборке STRATA_BUILD_HY4_FLASH=OFF - TU не входит в target_sources и не
rem компилируется ninja, поэтому мерка компиляции - отдельный nvcc -c переехавшего TU
rem (sm_86, -std=c++17 как в CUDA-ветке q4lite), плюс ninja strata x2 как sanity
rem (пере-конфигурация не ожидается: ни один правленый cmake-файл сюда не включён).
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
set PATH=F:\CUDA\cuda-13.3\bin;%PATH%
cd /d F:\tmp\build-nemotron-1217
nvcc -std=c++17 -I C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine/include --generate-code arch=compute_86,code=sm_86 -c C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine/src/kernels/cuda/mla/mla_latent_attn.cu -o mla_move_check.obj
echo NVCC_RC=%ERRORLEVEL%
ninja strata
echo STRATA_RC=%ERRORLEVEL%
ninja strata
echo STRATA2_RC=%ERRORLEVEL%
echo GATES-MLA-MOVE-DONE
exit /b 0