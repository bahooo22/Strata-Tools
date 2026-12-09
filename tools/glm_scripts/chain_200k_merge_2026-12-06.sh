#!/bin/sh
# chain_200k_merge_2026-12-06.sh - ждёт свободный GPU, перемеряет 200k (base x3, merge x3),
# при progress обновляет метрики, берёт UPSTREAM_PR_CHECK и MERGED, мержит sync в main и пушит.
set -u
GLM="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
SCR="$GLM/scripts"
OUT="$GLM/2026-12-06_session/merge-028/metrics"
WT="C:/Projects/Strata-3060Ti/tmp/wt-merge-028"
PACK=D:/Strata/packs/qwen4-abiray-iq4
TRUNK=D:/Strata/qwen4/trunk-abiray-iq4.gguf
PLE=D:/Strata/models/Abiray/Qwen4-35B-A3B-Uncensored-i1-IQ4_XS.gguf

# 1. ждать, пока GPU свободен (нет strata.exe)
for i in $(seq 1 120); do
  if ! tasklist //FI "IMAGENAME eq strata.exe" 2>/dev/null | grep -q strata.exe; then break; fi
  sleep 20
done
sleep 5

# 2. перемер 200k: base x3, merge x3
for i in 1 2 3; do
  python -X utf8 "$SCR/qwen4_probe_2026-12-05.py" --exe "G:/tmp/build-q4lite-df2/strata.exe" --pack "$PACK" --trunk "$TRUNK" --ple "$PLE" \
    --tag "base-200k-r$i" --out "$OUT" --ctx 204800 --kv q4_0 --chunk 2048 --spec 2 --gen 256 --prompt-tokens 17889
done
for i in 1 2 3; do
  python -X utf8 "$SCR/qwen4_probe_2026-12-05.py" --exe "G:/tmp/build-q4lite-merge028/strata.exe" --pack "$PACK" --trunk "$TRUNK" --ple "$PLE" \
    --tag "merge-200k-r$i" --out "$OUT" --ctx 204800 --kv q4_0 --chunk 2048 --spec 2 --gen 256 --prompt-tokens 17889
done

# 3. медианы, метрики, переходы и мерж в main
python -X utf8 "$SCR/finalize_200k_merge_2026-12-06.py"
