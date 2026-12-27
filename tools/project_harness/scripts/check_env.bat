@echo off
setlocal
set "VS_DIR=F:\Program Files\Microsoft Visual Studio\18\Professional"
set "CUDA_DIR=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3"
set "ROOT=%~dp0.."
set "ENGINE=%ROOT%\..\engine"
set "STRATA_DIR=%ENGINE%"

echo === Visual Studio ===
call "%VS_DIR%\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
if errorlevel 1 (echo [FAIL] vcvars64.bat & exit /b 1)
where cl >nul 2>&1 && (cl 2>&1 | findstr /C:"Version") || (echo [FAIL] cl.exe & exit /b 1)

echo === CUDA ===
if not exist "%CUDA_DIR%\bin\nvcc.exe" (echo [FAIL] nvcc not found in %CUDA_DIR% & exit /b 1)
"%CUDA_DIR%\bin\nvcc.exe" --version | findstr /C:"release"

echo === CMake / Ninja ===
set "PATH=%CUDA_DIR%\bin\x64;%CUDA_DIR%\bin;%STRATA_DIR%\.venv\Scripts;%PATH%"
where cmake >nul 2>&1 && (cmake --version | findstr /B /C:"cmake version") || (echo [FAIL] cmake & exit /b 1)
where ninja >nul 2>&1 && (ninja --version) || (echo [FAIL] ninja & exit /b 1)

echo === Model ===
if exist "D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf" (
  echo [ok] model present
) else (
  echo [warn] model not found: D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf
)

echo === GPU ===
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
echo [ok] environment check finished
exit /b 0
