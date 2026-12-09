@echo off
rem Конфигурация и сборка parity-тестов кандидата sync7f (отдельный каталог, STRATA_BUILD_TESTS=ON).
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul
set PATH=C:\Projects\Strata-3060Ti\engine\terminal\.venv\Scripts;%PATH%
set CMAKE=C:\Projects\Strata-3060Ti\engine\terminal\.venv\Lib\site-packages\cmake\data\bin\cmake.exe
"%CMAKE%" -S C:\Projects\Strata-3060Ti\tmp\wt-sync7f\engine -B G:\tmp\build-sync7f-tests -G Ninja -DCMAKE_MAKE_PROGRAM=ninja.exe ^
 -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=86 ^
 -DSTRATA_AMD_COMMUNITY_TUNING=ON -DSTRATA_BUILD_CONVERSATION_TESTS=OFF -DSTRATA_BUILD_HY4=OFF ^
 -DSTRATA_BUILD_HY4_FLASH=OFF -DSTRATA_BUILD_INKLING=OFF -DSTRATA_BUILD_INKLING2=OFF -DSTRATA_BUILD_LING32=OFF ^
 -DSTRATA_BUILD_SPLIT=OFF -DSTRATA_BUILD_TESTS=ON -DSTRATA_ENABLE_CUDA=ON -DSTRATA_ENABLE_HIP=OFF ^
 -DSTRATA_ENABLE_SYCL=OFF -DSTRATA_EXPERIMENTAL_SM60=OFF -DSTRATA_GEOMETRY=q4_lite -DSTRATA_HIP_GFX906=OFF ^
 -DSTRATA_KEEP_SYMBOLS=OFF -DSTRATA_NATIVE_EXPERTS=ON -DSTRATA_OWN_CPU_QUANT=ON -DSTRATA_PARITY_GFX1100_QSA_SCORES=OFF ^
 -DSTRATA_PORTABLE=ON -DSTRATA_Q6K_EXPERTS=ON -DSTRATA_WERROR=OFF -DSTRATA_WINDOW_MAX_T=auto
if errorlevel 1 ( echo CONFIGURE_FAILED & exit /b 1 )
"%CMAKE%" --build G:\tmp\build-sync7f-tests --target gemm_w16_parity iq_multi_parity native_expert_down_ref_test native_grouped_parity -j 4
echo RC=%ERRORLEVEL%
