#!/usr/bin/env bash
# build_1226.sh: сборка целей в F:/tmp/build-main-1226 без vcvars64 (MSVC env задан вручную).
# Usage: bash build_1226.sh strata-nemotron.exe strata.exe
set -e
export INCLUDE='F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Tools\MSVC\14.51.36231\include;C:\Program Files (x86)\Windows Kits\10\Include\10.0.28000.0\ucrt;C:\Program Files (x86)\Windows Kits\10\Include\10.0.28000.0\um;C:\Program Files (x86)\Windows Kits\10\Include\10.0.28000.0\shared;C:\Program Files (x86)\Windows Kits\10\Include\10.0.28000.0\winrt;C:\Program Files (x86)\Windows Kits\10\Include\10.0.28000.0\cppwinrt;F:\CUDA\cuda-13.3\include'
export LIB='F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Tools\MSVC\14.51.36231\lib\x64;C:\Program Files (x86)\Windows Kits\10\Lib\10.0.28000.0\ucrt\x64;C:\Program Files (x86)\Windows Kits\10\Lib\10.0.28000.0\um\x64;F:\CUDA\cuda-13.3\lib\x64'
export PATH="/f/Program Files/Microsoft Visual Studio/18/Professional/VC/Tools/MSVC/14.51.36231/bin/Hostx64/x64:/c/Program Files (x86)/Windows Kits/10/bin/10.0.28000.0/x64:/f/CUDA/cuda-13.3/bin:$PATH"
export TMP='F:\tmp\nvcc-tmp' TEMP='F:\tmp\nvcc-tmp'
mkdir -p /f/tmp/nvcc-tmp
cd /f/tmp/build-main-1226 && exec ninja -j 6 "$@"
