#!/bin/bash
set -u
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-08_session/heplus"
mkdir -p "$OUT"
for m in abiray heretic; do
  python -X utf8 "$S/heplus_runner.py" --model "$m" --out "$OUT" 2>&1 | tail -2
done
for m in kat huihui; do
  python -X utf8 "$S/heplus_runner.py" --model "$m" --exe "G:/tmp/build-r2/strata-q36.exe" --out "$OUT" 2>&1 | tail -2
done
echo HEPLUS_DONE
