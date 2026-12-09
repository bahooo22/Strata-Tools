#!/usr/bin/env bash
# I1. единственная ненайденная строка H: список dt в паритет-тесте main против kit-all.
# I2. где live тест upload-stream и его exe-имена.
# I3. что говорит гейт окна (#5715) в main: имя сообщения.
set -u
R="C:/Projects/Strata-3060Ti"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

echo "== I1. native_grouped_parity: список dt в main и в kit-all =="
git -C "$R/engine" grep -n -F 'for (int dt' HEAD -- src/kernels/native_grouped_parity.cpp 2>/dev/null | sed 's/^/  main: /'
git -C "$R/engine" grep -n -F 'for (int dt' 0f37b86e -- src/kernels/native_grouped_parity.cpp 2>/dev/null | sed 's/^/  kit-all: /'
echo "-- есть ли fmt 12 в инстанцировании grouped-ядра main (D_FMTS):"
git -C "$R/engine" grep -n -F 'STRATA_D_FMTS(X)' HEAD -- src/kernels/cuda/iq_kernels.cu | sed 's/^/  /' | head -4

echo
echo "== I2. тест upload-stream: исходник и собранный exe =="
find "$R/llama-kit" -maxdepth 4 -iname '*upload*stream*' -printf '%TY-%Tm-%Td %TH:%TM %10s %p\n' 2>/dev/null | sed 's/^/  /' | head
echo "-- собранные тест-экзешники в build-kit-cold и build-kit:"
for d in "$R/llama-kit/build-kit-cold" "$R/llama-kit/build-kit" "$R/llama-3cf"; do
  [ -d "$d" ] || continue
  find "$d" -name '*upload*stream*.exe' -printf '  %TY-%Tm-%Td %TH:%TM %10s %p\n' 2>/dev/null
done
echo "-- маркер в исходнике:"
git -C "$R/llama-kit" grep -l -F 'GGML_CUDA_UPLOAD_STREAM' HEAD 2>/dev/null | sed 's/^/  /' | head

echo
echo "== I3. сообщение гейта окна (#5715) в коде main =="
git -C "$R/engine" grep -n -I -E 'context window|does not fit|need .*MiB|free .*MiB' HEAD -- src/qwen36_engine.cu src/qwen35/q36_engine.cu 2>/dev/null | head -12 | sed 's/^/  /'
echo "-- строки OOM-сообщений llama-стороны, чтобы различить, чьё сообщение печатается:"
git -C "$R/llama-kit" grep -rn -I -E 'does not fit|requested .* but only' HEAD -- ggml/src/ggml-cuda/ggml-cuda.cu 2>/dev/null | head -6 | sed 's/^/  /'
