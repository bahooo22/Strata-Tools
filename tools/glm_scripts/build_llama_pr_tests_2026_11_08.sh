#!/usr/bin/env bash
# Сборка llama с тестами: MSVC 14.51 из VS18 (F:), Ninja, CUDA 13.3, sm_86.
# Запуск через vcvars64.bat, иначе Ninja-генератор не находит компилятор.
set -u
SRC="E:/tmp/verify-llama-pr"
BUILD="$SRC/build"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
VENV="C:/Projects/Strata-3060Ti/engine/.venv"
CM="$VENV/Lib/site-packages/cmake/data/bin/cmake.exe"
NINJA="$VENV/Scripts/ninja.exe"
VCVARS="F:/Program Files/Microsoft Visual Studio/18/Professional/VC/Auxiliary/Build/vcvars64.bat"

{
  echo "== configure =="
  cmd //c "call \"$(cygpath -w "$VCVARS")\" && \"$(cygpath -w "$CM")\" -S \"$(cygpath -w "$SRC")\" -B \"$(cygpath -w "$BUILD")\" -G Ninja -DCMAKE_MAKE_PROGRAM=\"$(cygpath -w "$NINJA")\" -DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=ON -DLLAMA_BUILD_TESTS=ON -DLLAMA_CURL=OFF -DCMAKE_CUDA_ARCHITECTURES=86 -DCMAKE_CUDA_COMPILER=F:/CUDA/cuda-13.3/bin/nvcc.exe" > "$G/pr-ctest-configure.log" 2>&1
  echo "configure_rc=$?"
  echo "== build =="
  cmd //c "call \"$(cygpath -w "$VCVARS")\" && \"$(cygpath -w "$CM")\" --build \"$(cygpath -w "$BUILD")\" -j 4" > "$G/pr-ctest-build.log" 2>&1
  echo "build_rc=$?"
  echo "== test binaries =="
  ls "$BUILD/bin" 2>/dev/null | grep -i "test" | head -n 12
} > "$G/pr-ctest-build.txt" 2>&1
echo "written: $G/pr-ctest-build.txt"
grep -E "configure_rc|build_rc" "$G/pr-ctest-build.txt"
echo "--- configure tail:"; tail -n 8 "$G/pr-ctest-configure.log"
echo "--- build tail:"; tail -n 8 "$G/pr-ctest-build.log"
