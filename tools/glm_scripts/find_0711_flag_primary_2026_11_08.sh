#!/bin/bash
# Первичник флагов точек 07.11 (Q5 80k/128k): поля b/ub в JSONL и наличие grid_run.py.
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
S="C:/Projects/Strata-3060Ti/harness/scripts"

echo "== где grid_run.py =="
ls -l "$S" 2>&1 | head -20
echo "rc=$?"

echo
echo "== JSONL 06-07.11 с тегами llmfan/heretic-80k/128k =="
for d in "$G/2026-11-06_session" "$G/2026-11-07_session"; do
  echo "--- $d"
  ls "$d" 2>/dev/null | grep -i "llmfan\|grid" | head -10
done

echo
echo "== поля b/ub/ncmoe в найденных jsonl =="
for f in "$G"/2026-11-0{6,7}_session/*.jsonl; do
  [ -e "$f" ] || continue
  if grep -q "heretic-80k\|heretic-128k\|llmfan" "$f"; then
    echo "--- $(basename "$f")"
    grep -o '"tag": *"[^"]*"' "$f" | sort -u | head -12
    grep -o '"b": *[0-9]*' "$f" | sort -u | head -5
    grep -o '"ub": *[0-9]*' "$f" | sort -u | head -5
    grep -o '"ncmoe": *[0-9]*' "$f" | sort -u | head -5
  fi
done
