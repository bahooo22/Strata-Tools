@echo off
rem Сборка прямой меры стека подкачки (memcpy -> pinned -> H2D) вне дерева проекта.
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
"F:\CUDA\cuda-13.3\bin\nvcc.exe" -O2 -std=c++17 "%~dp0bench_h2d_1218.cu" -o "E:\tmp\bench_h2d_1218.exe"
echo rc=%ERRORLEVEL%
