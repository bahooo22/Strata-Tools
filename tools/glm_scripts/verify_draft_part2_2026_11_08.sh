#!/usr/bin/env bash
# Вторая половина сверки черновика: plan/h2d/split-K/профили/4.1/176k + привязка MiB к окнам.
set -u
DOCS=/c/Projects/Strata-3060Ti/docs
OUT=/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/verify-draft-part2.txt
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

sec() { echo; echo "===== $1 ====="; }

{
sec "plan/2026-11-05-optimization-plan.md : 295-320 (изолированная A/B super-chunk)"
sed -n '295,320p' "$DOCS/plan/2026-11-05-optimization-plan.md" | cat -n

sec "grid-2026-11-08.md : 210-235 (§4.1 HauhauCS целиком + проценты)"
sed -n '210,235p' "$DOCS/measurements/grid-2026-11-08.md" | cat -n

sec "grid-2026-11-08.md : §3.4 (поиск)"
grep -n '3\.4' "$DOCS/measurements/grid-2026-11-08.md" | head -8
sed -n '171,190p' "$DOCS/measurements/grid-2026-11-08.md" | cat -n

sec "reports/2026-11-08-stock-vs-fork.md : 240-300 (привязка fp32/q4_0 MiB к окнам)"
sed -n '240,300p' "$DOCS/reports/2026-11-08-stock-vs-fork.md" | cat -n

sec "research/llama-h2d-overlap.ru.md : якоря"
grep -n -e '987\.3' -e '985\.9' -e '979\.3' -e '986\.7' -e 'a672c953' -e '6c01da62' -e 'шум' "$DOCS/research/llama-h2d-overlap.ru.md" | head -20

sec "split-K : упоминания в docs (RU)"
grep -rn -e 'split-K' -e 'split K' "$DOCS" --include='*.md' | grep -v '\.en\.md:' | head -20

sec "176k/192k в grid-2026-11-08.md"
grep -n -e '176k' -e '192k' -e '196 608' -e '139 276' "$DOCS/measurements/grid-2026-11-08.md" | head -20

sec "профили KAT: mtp / att_mb / reserve по окнам"
for f in /c/Projects/Strata-3060Ti/harness/config/strata-kat-iq4xs-*.json; do
  echo "--- $(basename "$f")"
  tr -d '\n' < "$f" | grep -o -e '"mtp"[^,]*' -e '"att_mb"[^,]*' -e '"vram_reserve_mib"[^,]*' -e '"prefill"[^,]*' -e '"ctx"[^,}]*' | head -8
  echo
done

sec "овещание: черновик ссылается на §3.4 строки 156-159 и §3.2 127-133 - фактические номера"
grep -n -e '^### ' -e '^## ' "$DOCS/measurements/grid-2026-11-08.md" | head -30
} > "$OUT" 2>&1
wc -l "$OUT"
