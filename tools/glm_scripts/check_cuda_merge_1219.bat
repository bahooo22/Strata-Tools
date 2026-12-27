@echo off
rem Мерж-гейт backends (сеанс 19.12): cuda-compile preset tools/check - геометрия Flash-Next
rem (другая shape-конфигурация против q4_lite-мерж-сборки): доказывает, что смерженные общие
rem исходники компилируются и не только под nemotron-геометрией. vcvars64 обязателен для nvcc/cl.
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
set PATH=F:\CUDA\cuda-13.3\bin;%PATH%
cd /d C:\Projects\Strata-3060Ti\tmp\wt-merge-1218
python tools/check --only cuda-compile --keep --json F:\tmp\build-merge-1218\check-cuda.json
echo CHECK_CUDA_RC=%ERRORLEVEL%
echo CHECK-CUDA-DONE
exit /b 0