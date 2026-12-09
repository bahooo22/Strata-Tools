#!/usr/bin/env bash
# Форма деградации prefill в журнале llmfan Q5_K_S 96k + состав пары RU/EN в docs/measurements.
set -u
TMP=/e/tmp
L="$TMP/llama-llmfan-q5-96k-p1.log"

echo "== чанков prompt processing в 96k =="
grep -a -c 'prompt processing' "$L"

echo
echo "== первые 4 =="
grep -a 'prompt processing' "$L" | head -n 4

echo
echo "== последние 4 =="
grep -a 'prompt processing' "$L" | tail -n 4

echo
echo "== 160k: чанков и последние 2 (на момент мерки) =="
grep -a -c 'prompt processing' "$TMP/llama-llmfan-q5-160k-p1.log"
grep -a 'prompt processing' "$TMP/llama-llmfan-q5-160k-p1.log" | tail -n 2

echo
echo "== файлы сетки 08.11 в docs/measurements =="
ls -la /c/Projects/Strata-3060Ti/docs/measurements/ | grep -a 'grid-2026-11-08'

echo
echo "== sha сборки llama форка из журнала =="
grep -a -m2 -E 'version|build' "$L" | head -n 3

date '+%H:%M:%S'
