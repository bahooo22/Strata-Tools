#!/usr/bin/env bash
# Первичник этапа F: содержимое JSONL llmfan Q5_K_S, флаги запуска 96k и прогресс 160k.
# Только чтение.
set -u

TMP=/e/tmp
GLM="/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
JSONL="$GLM/grid-llmfan-q5-2026-11-08.jsonl"

echo "== JSONL: число строк и содержимое =="
if [ -f "$JSONL" ]; then
  wc -l < "$JSONL"
  cat "$JSONL"
else
  echo "нет файла $JSONL"
fi

echo
echo "== 96k: командная строка и параметры из журнала =="
grep -a -E '^0?[0-9]?\.[0-9]{2}\.[0-9]{3}|build:|version|main:.*model|loading model|n_ctx|n_gpu_layers|--' \
  "$TMP/llama-llmfan-q5-96k-p1.log" 2>/dev/null | head -n 30

echo
echo "== 96k: сколько слоёв на GPU и на CPU =="
grep -a -E 'offloaded|LLAMA_MODEL_OFFLOAD|n_gpu_layers|CPU buffer|cpu mape|load_tensors|KV buffer|unified' \
  "$TMP/llama-llmfan-q5-96k-p1.log" 2>/dev/null | head -n 25

echo
echo "== батник 96k как запущен =="
for c in /c/Projects/Strata-3060Ti/harness/run_llama_llmfan-q5_96k.bat \
         /c/Projects/Strata-3060Ti/harness/profiles-drafts/run_llama_llmfan-q5_96k.bat \
         "$TMP/bats-fixed/run_llama_llmfan-q5_96k.bat"; do
  if [ -f "$c" ]; then
    echo "--- $c"
    grep -a -E 'llama-server|--' "$c" | head -n 12
  fi
done

echo
echo "== 160k: прогресс на данный момент =="
tail -n 12 "$TMP/llama-llmfan-q5-160k-p1.log" 2>/dev/null

echo
echo "== батник 160k =="
for c in /c/Projects/Strata-3060Ti/harness/run_llama_llmfan-q5_160k.bat \
         /c/Projects/Strata-3060Ti/harness/profiles-drafts/run_llama_llmfan-q5_160k.bat \
         "$TMP/bats-fixed/run_llama_llmfan-q5_160k.bat"; do
  if [ -f "$c" ]; then
    echo "--- $c"
    grep -a -E 'llama-server|--' "$c" | head -n 12
  fi
done

echo
echo "== старые точки Q5 в журналах 01.11/02.11 (для контекста pp) =="
grep -a -l 'Q5' "$TMP"/*.log 2>/dev/null | head -n 8
grep -a -h -E 'prompt eval time' "$TMP"/llama-bench-llmfan-q5-128k.log 2>/dev/null | tail -n 3

date '+%H:%M:%S'
