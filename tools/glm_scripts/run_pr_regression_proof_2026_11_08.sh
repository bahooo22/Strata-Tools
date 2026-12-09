#!/usr/bin/env bash
# Доказательство регрессионного теста: без хунка ggml-cuda.cu тест обязан падать, с ним — проходить.
# Берём текущий (исправленный) файл в копию, откатываем к состоянию до патча, собираем, гоняем тест,
# затем возвращаем копию и пересобираем обратно.
set -u
SRC="E:/tmp/verify-llama-pr"
BUILD="$SRC/build"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
VENV="C:/Projects/Strata-3060Ti/engine/.venv"
CM="$VENV/Lib/site-packages/cmake/data/bin/cmake.exe"
CTEST="$VENV/Lib/site-packages/cmake/data/bin/ctest.exe"
VCVARS="F:/Program Files/Microsoft Visual Studio/18/Professional/VC/Auxiliary/Build/vcvars64.bat"
KEEP="E:/tmp/ggml-cuda-fixed.cu"

cp "$SRC/ggml/src/ggml-cuda/ggml-cuda.cu" "$KEEP" || exit 1
cd "$SRC" || exit 1
git checkout -- ggml/src/ggml-cuda/ggml-cuda.cu
echo "== без хунка: файл откачен, HEAD=$(git rev-parse --short HEAD), diff=$(git status --short | wc -l) изменений" > "$G/pr-regression-before.txt"
cmd //c "call \"$(cygpath -w "$VCVARS")\" && \"$(cygpath -w "$CM")\" --build \"$(cygpath -w "$BUILD")\" -j 3" >> "$G/pr-regression-before.txt" 2>&1
echo "build_rc=$?" >> "$G/pr-regression-before.txt"
"$CTEST" --test-dir "$BUILD" -R test-cuda-upload-stream --output-on-failure >> "$G/pr-regression-before.txt" 2>&1
echo "test_rc=$?" >> "$G/pr-regression-before.txt"
tail -n 6 "$G/pr-regression-before.txt"

cp "$KEEP" "$SRC/ggml/src/ggml-cuda/ggml-cuda.cu"
echo "== с хунком: файл возвращён" > "$G/pr-regression-after.txt"
cmd //c "call \"$(cygpath -w "$VCVARS")\" && \"$(cygpath -w "$CM")\" --build \"$(cygpath -w "$BUILD")\" -j 3" >> "$G/pr-regression-after.txt" 2>&1
echo "build_rc=$?" >> "$G/pr-regression-after.txt"
"$CTEST" --test-dir "$BUILD" -R test-cuda-upload-stream --output-on-failure >> "$G/pr-regression-after.txt" 2>&1
echo "test_rc=$?" >> "$G/pr-regression-after.txt"
tail -n 6 "$G/pr-regression-after.txt"
