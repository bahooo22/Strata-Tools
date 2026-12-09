#!/usr/bin/env bash
# Что нужно, чтобы собрать и запустить тест upload-stream на уже собранном дереве llama.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
L='C:/Projects/Strata-3060Ti/llama-kit'

echo "=== env-флаг гейта теста ==="
grep -n "getenv\|GITHUB\|skip\|SKIP" "$L/tests/test-cuda-upload-stream.cpp" | head -12 | sed 's/^/  /' | cut -c1-190
echo "--- объявление цели в tests/CMakeLists.txt (440..450) ---"
sed -n '438,450p' "$L/tests/CMakeLists.txt" | sed 's/^/  /'

echo
echo "=== генератор и ключевые кэши build-kit ==="
grep -n "^CMAKE_GENERATOR:\|^CMAKE_BUILD_TYPE:\|^CMAKE_CUDA_ARCHITECTURES\|^CMAKE_C_COMPILER:\|^CMAKE_CXX_COMPILER:\|^CMAKE_CUDA_COMPILER:\|^LLAMA_CURL:\|^GGML_CUDA:\|^STRATA_\|^CMAKE_MAKE_PROGRAM" "$L/build-kit/CMakeCache.txt" | head -14 | sed 's/^/  /'

echo
echo "=== как собирается llama в build_kit.ps1 (строки 620..660) ==="
sed -n '620,660p' /c/Projects/Strata-3060Ti/harness/scripts/build_kit.ps1 | sed 's/^/  /' | cut -c1-190

echo
echo "=== sha256 того, что уедет в комплект (8 файлов llama) ==="
for f in llama-server.exe llama-server-impl.dll ggml.dll ggml-base.dll ggml-cpu.dll ggml-cuda.dll llama.dll llama-common.dll mtmd.dll; do
  p="$L/build-kit/bin/$f"
  [ -f "$p" ] && printf '  %-24s %s\n' "$f" "$(sha256sum "$p" | cut -c1-16)" || printf '  %-24s ОТСУТСТВУЕТ\n' "$f"
done
