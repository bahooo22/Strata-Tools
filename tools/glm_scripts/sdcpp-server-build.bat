@echo off
rem V2c long-lived process: regenerate (ninja moved to Python 3.12) and build sd-server
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" || exit /b 1
set "PATH=C:\Users\eXample\AppData\Local\Programs\Python\Python312\Scripts;F:\CUDA\cuda-13.3\bin;%PATH%"
cmake -G Ninja -S "C:\Projects\Strata-3060Ti\sd.cpp\src" -B "C:\Projects\Strata-3060Ti\sd.cpp\build" ^
  -DCMAKE_MAKE_PROGRAM="C:/Users/eXample/AppData/Local/Programs/Python/Python312/Scripts/ninja.exe" ^
  -DCMAKE_BUILD_TYPE=Release -DSD_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=86 ^
  -DSD_BUILD_EXAMPLES=ON -DSD_BUILD_SHARED_LIBS=OFF -DGGML_NATIVE=ON ^
  -DSD_WEBM=ON -DSD_WEBP=ON ^
  -DCUDAToolkit_ROOT=F:\CUDA\cuda-13.3 -DCMAKE_CUDA_COMPILER=F:\CUDA\cuda-13.3\bin\nvcc.exe || exit /b 2
cmake --build "C:\Projects\Strata-3060Ti\sd.cpp\build" --target sd-server -j 6 || exit /b 3
echo SERVER-BUILD-OK
