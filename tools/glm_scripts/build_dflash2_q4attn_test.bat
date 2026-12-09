@echo off
rem build_dflash2_q4attn_test.bat - manual build of the numerical attention test against the ported dflash2.cu.
setlocal
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul
set PATH=F:\CUDA\cuda-13.3\bin;%PATH%
cd /d E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-12-06_session\dflash2-port
nvcc.exe -std=c++17 -arch=sm_86 -O2 ^
 -I "C:\Projects\Strata-3060Ti\tmp\wt-dflash2-q4\engine\include" ^
 -I "C:\Projects\Strata-3060Ti\tmp\wt-dflash2-q4\engine\src\kernels\cuda" ^
 "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\dflash2_q4attn_test.cu" ^
 "C:\Projects\Strata-3060Ti\tmp\wt-dflash2-q4\engine\src\kernels\cuda\dflash2.cu" ^
 -o dflash2_q4attn_test.exe
if errorlevel 1 exit /b 6
dflash2_q4attn_test.exe
exit /b %errorlevel%
