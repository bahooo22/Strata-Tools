#!/usr/bin/env bash
# Разведка первичника для двух строк таблицы раздела 5: откуда 703.8 (80k) и 663.0 (128k) на Q5_K_S.
set -u
TMP=/e/tmp
DOCS=/c/Projects/Strata-3060Ti/docs
GLM="/e/eXample/Documents/Source/Github/_work_with_llm/glm"

echo "== все llama-логи с q5/llmfan, с датами =="
ls -la "$TMP" | grep -a -iE 'llmfan|q5' | grep -a -v '\.jsonl$'

echo
echo "== где в docs встречаются 703.8 и 663.0 =="
grep -rn -E '703\.8|663\.0|832\.5|815\.9' "$DOCS" 2>/dev/null | head -n 20

echo
echo "== где в jsonl glm встречается 703.8 / 663.0 =="
grep -rl -E '703\.8|663\.0' "$GLM"/2026-11-0*_session/*.jsonl 2>/dev/null

echo
echo "== точки Q5 в jsonl 02.11 (ub-llama-80k, filled-llama-81920-q5-smart) =="
for f in "$GLM/2026-11-02_session/ub-llama-80k.jsonl" \
         "$GLM/2026-11-02_session/filled-llama-81920-q5-smart.jsonl" \
         "$GLM/2026-11-02_session/filled-llama-81920-q5-smart-r2.jsonl"; do
  [ -f "$f" ] || continue
  echo "--- $(basename "$f")"
  head -c 700 "$f"
  echo
done

echo
echo "== что говорит grid-2026-11-07.md про llmfan Q5 =="
grep -n -iE 'llmfan|Q5_K_S' "$DOCS/measurements/grid-2026-11-07.md" 2>/dev/null | head -n 12

echo
echo "== журналы llama 01.11/02.11: есть ли в них prompt eval 663/703 =="
grep -a -h -E 'prompt eval time' "$TMP"/llama-bench-llmfan-q5-128k.log 2>/dev/null | tail -n 2
ls -la "$TMP" | grep -a -iE 'ub-llama|llama-80k|q5' | head -n 10

date '+%H:%M:%S'
