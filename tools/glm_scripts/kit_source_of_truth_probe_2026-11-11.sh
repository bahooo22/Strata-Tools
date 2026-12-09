#!/usr/bin/env bash
# Три меры перед решением, что считать «одной точкой истины»:
#  1) есть ли все оптимизационные коммиты Страты в main;
#  2) в каком дереве llama лежит полный набор наших патчей;
#  3) сколько реально длилась последняя сборка движка.
set -u
R=/c/Projects/Strata-3060Ti

echo "=== 1. main Страты: содержит ли каждый ключевой коммит ==="
for c in d797be8b 8a35ef50 ac346145 60b3aca9; do
  d=$(git -C "$R/engine" log -1 --format=%s "$c" 2>/dev/null | cut -c1-58)
  if git -C "$R/engine" merge-base --is-ancestor "$c" main 2>/dev/null; then
    printf "  в main   %s  %s\n" "$c" "$d"
  else
    printf "  НЕТ      %s  %s\n" "$c" "$d"
  fi
done
echo "  ветки, где живут FA/GDN/super:"
for c in $(git -C "$R/engine" log --all --oneline --format=%h --grep="FA mma\|gdn\|super" -i 2>/dev/null | head -8); do
  printf "    %s -> %s | %s\n" "$c" \
    "$(git -C "$R/engine" branch --contains "$c" 2>/dev/null | tr -d ' *' | tr '\n' ',' )" \
    "$(git -C "$R/engine" log -1 --format=%s "$c" | cut -c1-50)"
done
echo "  маркеры оптимизаций в дереве main:"
for m in gdn_scan fa_mma super_chunk strata_cuda_mmq pinned_arena; do
  printf "    %-14s файлов: %s\n" "$m" "$(git -C "$R/engine" grep -l "$m" main -- '*.cu' '*.cpp' '*.h' 2>/dev/null | wc -l)"
done

echo
echo "=== 2. деревья llama: наши коммиты поверх апстрима ==="
for d in llama.cpp llama-master llama-pr llama-3cf; do
  n=$(git -C "$R/$d" log --oneline --no-merges -30 2>/dev/null | grep -cE "llama:|CUDA: " )
  printf "  %-13s HEAD %-10s своих-коммитов-в-последних-30: %s\n" "$d" \
    "$(git -C "$R/$d" rev-parse --short HEAD 2>/dev/null)" "$n"
  git -C "$R/$d" log --oneline -6 2>/dev/null | grep -E "llama:|h2d|upload|graph|cache" | sed 's/^/      /' | head -6
done
echo "  есть ли патчи в bench-3060ti (дерево llama.cpp):"
for m in GGML_CUDA_GRAPH_NODES upload_stream moe_cache h2d; do
  printf "    %-22s файлов: %s\n" "$m" "$(git -C "$R/llama.cpp" grep -l "$m" bench-3060ti -- 'ggml' 2>/dev/null | wc -l)"
done
echo "  те же маркеры в h2d-hooks-head (дерево llama-master):"
for m in GGML_CUDA_GRAPH_NODES upload_stream moe_cache h2d; do
  printf "    %-22s файлов: %s\n" "$m" "$(git -C "$R/llama-master" grep -l "$m" h2d-hooks-head -- 'ggml' 2>/dev/null | wc -l)"
done
echo "  отставание от апстрима по обоим деревьям:"
for d in llama.cpp llama-master; do
  printf "    %-13s %s\n" "$d" "$(git -C "$R/$d" rev-list --count HEAD..origin/master 2>/dev/null)"
done

echo
echo "=== 3. длительность последних сборок по логам ==="
for f in "$R/artifacts/build-engine.log" "$R"/artifacts/*build*.log; do
  [ -f "$f" ] || continue
  printf "  %-70s %8s байт  %s\n" "$(basename "$f")" "$(du -b "$f" | cut -f1)" "$(stat -c %y "$f" | cut -c1-16)"
done
grep -cE "^\[[0-9]+/[0-9]+\]" "$R/artifacts/build-engine.log" 2>/dev/null | sed 's/^/  шагов ninja в build-engine.log: /'
