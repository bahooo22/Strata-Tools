rem АРХИВ: сборка эпохи 0.2.11–0.2.15 (пути engine-all/llama.cpp), не использовать. Актуальный сборщик —
rem build_strata_nommq_2026-11-19.ps1 (0.2.18, без MMQ). Оставлен как история.
@echo off
rem Чистая сборка engine-all после правки маршрута Q2_K: движок strata-q36, DSO strata_kq и паритет-тест.
rem Отдельный каталог build-q3: прежний build перенесён вместе с деревом и его ninja компилирует E:/tmp/engine-all,
rem то есть бинарь из него не содержит правок этого дерева. Старый build не трогаем.
setlocal
set "ENGINE=E:\eXample\Documents\Source\Github\Strata-3060Ti\engine-all"
set "LLAMA=E:\eXample\Documents\Source\Github\Strata-3060Ti\llama.cpp"
set "VENV=E:\eXample\Documents\Source\Github\Strata-3060Ti\engine\.venv"
set "VS_DIR=F:\Program Files\Microsoft Visual Studio\18\Professional"
set "CUDA_DIR=F:\CUDA\cuda-13.3"
set "CMAKE=%VENV%\Lib\site-packages\cmake\data\bin\cmake.exe"

call "%VS_DIR%\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b 1
set "PATH=%CUDA_DIR%\bin;%VENV%\Scripts;%PATH%"

"%CMAKE%" -S "%ENGINE%" -B "%ENGINE%\build-q3" -G Ninja -DCMAKE_BUILD_TYPE=Release ^
  -DCMAKE_MAKE_PROGRAM="%VENV%\Scripts\ninja.exe" ^
  -DSTRATA_ENABLE_CUDA=ON -DSTRATA_ENABLE_HIP=OFF -DSTRATA_ENABLE_SYCL=OFF ^
  -DCMAKE_CUDA_ARCHITECTURES=86 -DCMAKE_CUDA_COMPILER="%CUDA_DIR%\bin\nvcc.exe" ^
  -DSTRATA_GGML_DIR="%LLAMA%" ^
  -DSTRATA_MMQ_KQUANTS=ON -DSTRATA_MMQ_TQ_OVERLAY=ON -DSTRATA_MMQ_TAB=OFF ^
  -DSTRATA_NATIVE_EXPERTS=ON -DSTRATA_Q6K_EXPERTS=ON -DSTRATA_PREFILL_MMQ=OFF ^
  -DSTRATA_ORCA_Q4KS_MMQ=OFF -DSTRATA_AMD_COMMUNITY_TUNING=ON ^
  -DSTRATA_BUILD_TESTS=ON -DSTRATA_BUILD_CONVERSATION_TESTS=OFF -DSTRATA_BUILD_DSV41=OFF
if errorlevel 1 exit /b 2

"%CMAKE%" --build "%ENGINE%\build-q3" --target strata-q36 strata_kq native_expert_parity -j 4
exit /b %errorlevel%