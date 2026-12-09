@echo off
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
if errorlevel 1 exit /b 2
"C:\Projects\Strata-3060Ti\engine\terminal\.venv\Lib\site-packages\cmake\data\bin\cmake.exe" -S "F:\tmp\expert-types\engine" -B "F:\tmp\expert-types-build-noq6" -G Ninja -DCMAKE_MAKE_PROGRAM="C:\Projects\Strata-3060Ti\engine\terminal\.venv\Scripts\ninja.exe" -DCMAKE_CXX_COMPILER="F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Tools\MSVC\14.51.36231\bin\Hostx64\x64\cl.exe" -DCMAKE_CUDA_COMPILER="F:\CUDA\cuda-13.3\bin\nvcc.exe" -DCMAKE_CUDA_ARCHITECTURES=86;89;120 -DSTRATA_ENABLE_CUDA=ON -DSTRATA_ENABLE_HIP=OFF -DSTRATA_BUILD_TESTS=ON -DSTRATA_Q6K_EXPERTS=OFF -DSTRATA_PORTABLE=ON -DSTRATA_NATIVE_EXPERTS=ON -DSTRATA_OWN_CPU_QUANT=ON -DSTRATA_GEOMETRY=flash_next -DSTRATA_MMQ=ON -DSTRATA_MMQ_KQUANTS=ON -DSTRATA_MMQ_TQ_OVERLAY=ON -DSTRATA_WERROR=OFF
if errorlevel 1 exit /b 5
"C:\Projects\Strata-3060Ti\engine\terminal\.venv\Scripts\ninja.exe" -C "F:\tmp\expert-types-build-noq6" strata-q36 native_grouped_parity iq_multi_parity native_expert_parity
exit /b %ERRORLEVEL%
