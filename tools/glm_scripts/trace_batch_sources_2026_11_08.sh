#!/bin/bash
# Как мерки передают -b вместе с -ub: кто ставил свипы -ub 512/2048/4096 и какой был -b.
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
S="C:/Projects/Strata-3060Ti/harness/scripts"

echo "== все вхождения -ub и -b в мерках =="
for f in "$G"/*.py "$S"/*.py; do
  m=$(grep -n '"-ub"\|"-b"\|--ub\b\|--batch' "$f" 2>/dev/null)
  if [ -n "$m" ]; then
    echo "--- $(basename "$f")"
    echo "$m" | head -8
  fi
done

echo
echo "== grid_sweep.py: как собирает флаги =="
grep -n "ub\|batch\|cmd\|LIVE\|subprocess" "$S/grid_sweep.py" | head -25

echo
echo "== live_llama_128k.py: дефолты batch/ub и server_arg =="
grep -n "add_argument\|batch\|ub\b" "$G/live_llama_128k.py" 2>/dev/null | head -20
echo "rc=$?"
