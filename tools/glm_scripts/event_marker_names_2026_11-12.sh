#!/usr/bin/env bash
# M. Настоящие имена для строк LEVERS, которые метку не нашли: событийное время жизни копий
#    и сверка gdn_scan (рычаг отклонён по скорости, но код в main жив - надо различать).
set -u
R="C:/Projects/Strata-3060Ti"

echo "== M1. коммит, принёсший upload-стрим, и его идентификаторы =="
c=$(git -C "$R/llama-kit" log --format=%H -S 'GGML_CUDA_UPLOAD_STREAM' refs/heads/kit-all-sync -- ggml/src/ggml-cuda/ggml-cuda.cu | tail -1)
echo "  коммит: ${c:-НЕ НАЙДЕН}"
if [ -n "$c" ]; then
  git -C "$R/llama-kit" show --format='%h %ad %s' --date=short "$c" -- ggml/src/ggml-cuda/ggml-cuda.cu \
    | grep -E '^\+' | grep -oE '\b[a-z_]*event[a-z_]*\b|\b[a-z_]*upload[a-z_]*\b|\bGGML_CUDA_[A-Z_]+' | sort | uniq -c | sort -rn | head -15 | sed 's/^/  /'
fi

echo
echo "== M2. есть ли у апстрима что-то похожее на «event per copy lifetime» =="
for m in 'cudaEventCreate' 'event_t' 'copy_synced' 'ggml_cuda_upload_stream_enabled' 'n_copies' 'max_copies'; do
  k=$(git -C "$R/llama-kit" grep -c -F "$m" refs/heads/kit-all-sync -- ggml/src/ggml-cuda 2>/dev/null | awk -F: '{s+=$3} END{print s+0}')
  u=$(git -C "$R/llama-kit" grep -c -F "$m" origin/master -- ggml/src/ggml-cuda 2>/dev/null | awk -F: '{s+=$3} END{print s+0}')
  echo "  [$m] ours=$k upstream=$u"
done

echo
echo "== M3. gdn_scan: где живёт и есть ли у апстрима =="
git -C "$R/engine" grep -c -F 'gdn_scan' refs/heads/main 2>/dev/null | head -5 | sed 's/^/  main: /'
echo "  upstream/main hits: $(git -C "$R/engine" grep -c -F 'gdn_scan' upstream/main 2>/dev/null | awk -F: '{s+=$3} END{print s+0}')"
echo "  файлы: $(git -C "$R/engine" grep -l -F 'gdn_scan' refs/heads/main 2>/dev/null | tr '\n' ' ' | cut -c1-200)"

echo
echo "== M4. env-рычаги Страты в main (для сверки с собранным exe) =="
git -C "$R/engine" grep -h -o -E 'STRATA_[A-Z0-9_]+' refs/heads/main -- src | sort -u | head -30 | tr '\n' ' '
