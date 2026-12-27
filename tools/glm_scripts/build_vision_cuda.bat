@echo off
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul
"C:\Projects\Strata-3060Ti\engine\terminal\.venv\Scripts\cmake.exe" -G Ninja -DCMAKE_MAKE_PROGRAM=C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/ninja.exe -S C:/Projects/Strata-3060Ti/tmp/wt-upstream-1215/terminal/tools/vision -B F:/tmp/build-vision-cuda -DCMAKE_BUILD_TYPE=Release -DSTRATA_VISION_CUDA=ON -DSTRATA_PORTABLE=OFF -DCMAKE_CUDA_ARCHITECTURES=86 -DCMAKE_CUDA_COMPILER=F:/CUDA/cuda-13.3/bin/nvcc.exe -DCUDAToolkit_ROOT=F:/CUDA/cuda-13.3 || exit /b 1
"C:\Projects\Strata-3060Ti\engine\terminal\.venv\Scripts\cmake.exe" --build F:/tmp/build-vision-cuda --target strata-vision -- -j 8
exit /b %ERRORLEVEL%
