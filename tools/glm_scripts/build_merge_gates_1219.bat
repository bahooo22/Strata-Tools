@echo off
rem Мерж-гейты (сеанс 19.12): mla_latent_attn.cu не входит в q4_lite-сборку
rem (STRATA_BUILD_HY4_FLASH=OFF), поэтому мерка компиляции - отдельный nvcc -c
rem (sm_86, -std=c++17), плюс ninja strata x2 как sanity (мерж правил cmake-файлы:
rem вторая пересборка проверяет стабильность ре-конфигурации).
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
set PATH=F:\CUDA\cuda-13.3\bin;%PATH%
cd /d F:\tmp\build-merge-1218
nvcc -std=c++17 -I C:/Projects/Strata-3060Ti/tmp/wt-merge-1218/engine/include --generate-code arch=compute_86,code=sm_86 -c C:/Projects/Strata-3060Ti/tmp/wt-merge-1218/engine/src/kernels/cuda/mla/mla_latent_attn.cu -o mla_merge_check.obj
echo NVCC_RC=%ERRORLEVEL%
ninja strata > ninja2.log 2>&1
echo STRATA_RC=%ERRORLEVEL%
ninja strata > ninja3.log 2>&1
echo STRATA2_RC=%ERRORLEVEL%
echo GATES-MERGE-DONE
exit /b 0