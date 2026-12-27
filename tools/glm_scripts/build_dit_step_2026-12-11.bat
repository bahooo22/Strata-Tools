@echo off
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul
cd /d C:\Projects\Strata-3060Ti\engine
if not exist engine-image mkdir engine-image
set LOG=E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-12-11_session\logs\dit-step-build-2026-12-11.log
"F:\CUDA\cuda-13.3\bin\nvcc.exe" -O3 -std=c++17 -arch=native -Iengine\include -Iengine\src\image\te -Xcompiler /fp:precise engine\src\image\dit\qi21_dit_step_main.cpp engine\src\image\dit\qi21_dit.cu engine\src\image\dit\qi21_dit_stream.cu engine\src\image\dit\qi21_kernels.cu engine\src\image\dit\dit_gemm.cu engine\src\image\dit\qi21_rope.cpp engine\src\image\te\te_dequant.cu engine\src\image\te\te_dequant_host.cpp -lcublas -o engine-image\strata-dit-step.exe > "%LOG%" 2>&1
echo RC=%ERRORLEVEL% >> "%LOG%"
type "%LOG%"
