#!/usr/bin/env bash
# Состояние носителей перед слиянием мер и перепаковкой комплекта (шаг #322).
#
# Три вопроса, на которые мерка обязана ответить числом, а не словами:
# 1) бинарь теста свежее проверяемого исходника и проверяемой библиотеки (иначе «Passed»
#    относится к прежней сборке);
# 2) какие частичные меры лежат и полны ли они по обоим движкам;
# 3) что сейчас в дереве-кандидате комплекта (старая или новая ggml-cuda.dll).
set -u
L='C:/Projects/Strata-3060Ti/llama-kit'
D='C:/Projects/Strata-3060Ti/dist'
echo "=== 1. возраст артефактов теста ==="
for f in "$L/tests/test-cuda-upload-stream.cpp" \
         "$L/build-kit/bin/test-cuda-upload-stream.exe" \
         "$L/build-kit/bin/ggml-cuda.dll" \
         "$L/ggml/src/ggml-cuda/ggml-cuda.cu"; do
  [ -f "$f" ] && printf '  %s  %s\n' "$(date -r "$f" '+%Y-%m-%d %H:%M:%S')" "$f" || printf '  НЕТ  %s\n' "$f"
done
echo "  HEAD llama-kit: $(git -C "$L" rev-parse --short HEAD 2>/dev/null)  ($(git -C "$L" log -1 --format=%s 2>/dev/null | cut -c1-60))"

echo
echo "=== 2. меры в dist ==="
for d in "$D/gpu-infer-kit" "$D/gpu-infer-kit-kitall"; do
  echo "--- $d"
  ls -1 "$d" 2>/dev/null | sed 's/^/    /'
  for j in "$d"/*.json "$d"/*.partial.json; do
    [ -f "$j" ] && printf '    %8s  %s\n' "$(wc -c < "$j")" "$(basename "$j")"
  done
done

echo
echo "=== 3. дерево-кандидат и эталонная поставка: размеры ==="
for f in ggml-cuda.dll llama.dll ggml.dll llama-server.exe; do
  a=$(stat -c %s "$D/gpu-infer-kit/bin/$f" 2>/dev/null || echo нет)
  b=$(stat -c %s "$D/gpu-infer-kit-kitall/bin/$f" 2>/dev/null || echo нет)
  n=$(stat -c %s "$L/build-kit/bin/$f" 2>/dev/null || echo нет)
  printf '  %-20s old=%-14s kitall=%-14s build=%s\n' "$f" "$a" "$b" "$n"
done

echo
echo "=== 4. сборки strata ==="
for d in 'C:/Projects/Strata-3060Ti/engine/build-kit' "$D/gpu-infer-kit/bin"; do
  echo "--- $d"
  ls -1 "$d" 2>/dev/null | head -12 | sed 's/^/    /'
done
