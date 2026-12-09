#!/usr/bin/env bash
# L. Фактические идентификаторы-маркеры для каждой строки LEVERS в our_patches_still_apply_*.py.
#    Берём имена из кода, а не из памяти: метка обязана находиться в нашей ветке и отсутствовать
#    (или находиться) в дереве апстрима - иначе мера врёт.
set -u
R="C:/Projects/Strata-3060Ti"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

echo "== L1. Страта: FA-механизм (прежняя метка 'fa_mma' ничего не находила) =="
git -C "$R/engine" grep -h -o -E '\b[a-zA-Z_][A-Za-z0-9_]{3,}\b' refs/heads/main -- src/kernels/cuda/fa_attention.cu src/kernels/cuda/fa_mma.cu 2>/dev/null | sort | uniq -c | sort -rn | head -12
echo "-- файлы FA в main:"
git -C "$R/engine" ls-tree -r --name-only refs/heads/main | grep -i -E 'fa_|_fa|attention' | head -12 | sed 's/^/  /'
echo "-- маркер ENV и имя ядра:"
for m in 'STRATA_Q36_FA_LAYER' 'fa_layer' 'fa_tile' 'mma16816' 'm16n8k16'; do
  echo "  [$m] main=$(git -C "$R/engine" grep -c -F "$m" refs/heads/main 2>/dev/null | awk -F: '{s+=$3} END{print s+0}') upstream=$(git -C "$R/engine" grep -c -F "$m" upstream/main 2>/dev/null | awk -F: '{s+=$3} END{print s+0}')"
done

echo
echo "== L2. Страта: super-chunk (xsuper жив; 'stream_base' проверить) =="
for m in 'xsuper' 'hsuper' 'stream_base' 'super_chunk' 'STRATA_Q36_SUPER_CHUNK'; do
  echo "  [$m] main=$(git -C "$R/engine" grep -c -F "$m" refs/heads/main 2>/dev/null | awk -F: '{s+=$3} END{print s+0}') upstream=$(git -C "$R/engine" grep -c -F "$m" upstream/main 2>/dev/null | awk -F: '{s+=$3} END{print s+0}')"
done

echo
echo "== L3. Страта: gdn_scan (рычаг отклонён - должен отсутствовать в main) =="
for m in 'gdn_scan' 'GDN_COLS' 't_gdn'; do
  echo "  [$m] main=$(git -C "$R/engine" grep -c -F "$m" refs/heads/main 2>/dev/null | awk -F: '{s+=$3} END{print s+0}')"
done

echo
echo "== L4. llama kit-all-sync: upload-стрим, событийное время жизни, n_copies =="
for m in 'GGML_CUDA_UPLOAD_STREAM' 'upload_stream' 'upload_stream_' 'h2d_event' 'copy_event' 'n_copies' 'GGML_SCHED_COPIES'; do
  k=$(git -C "$R/llama-kit" grep -c -F "$m" refs/heads/kit-all-sync 2>/dev/null | awk -F: '{s+=$3} END{print s+0}')
  u=$(git -C "$R/llama-kit" grep -c -F "$m" origin/master 2>/dev/null | awk -F: '{s+=$3} END{print s+0}')
  echo "  [$m] kit-all-sync=$k origin/master(в той же репе)=$u"
done
echo "-- идентификаторы вокруг нашего upload-стрима (фактические имена):"
git -C "$R/llama-kit" grep -n -F 'upload_stream' refs/heads/kit-all-sync -- ggml/src/ggml-cuda/ggml-cuda.cu | head -8 | sed 's/^/  /'

echo
echo "== L5. moe-cache-tune: метка 'marks[-1]' =="
git -C "$R/llama-kit" grep -n -E 'marks\[-1\]|already excluded|excluded' refs/heads/kit-all-sync -- scripts/moe-cache-tune.py | head -6 | sed 's/^/  /'
echo "-- есть ли то же у апстрима (scripts/moe-cache-tune.py в origin/master):"
git -C "$R/llama-kit" ls-tree -r --name-only origin/master 2>/dev/null | grep -i 'moe-cache-tune' | sed 's/^/  /'
