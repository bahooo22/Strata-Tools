#!/bin/bash
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-10_session/accept-7db"
C7="G:/tmp/build-sync7db"
B3="G:/tmp/build-sync3c"
mkdir -p "$OUT"

run() {
  python -X utf8 "$S/ctx_bench.py" --model "$2" --window "$3" --suite full --exe "$4" --out "$OUT" --tag "$1" 2>&1 | tail -1
  sleep 25
}
# warm-up
run warm-q4 abiray 32k "$C7/strata.exe"
for i in 1 2 3; do
  run "cand-q4-32k-$i" abiray 32k "$C7/strata.exe"
  run "base-q4-32k-$i" abiray 32k "$B3/strata.exe"
done
for i in 1 2 3; do
  run "cand-q36-32k-$i" kat 32k "$C7/strata-q36.exe"
  run "base-q36-32k-$i" kat 32k "$B3/strata-q36.exe"
done
for w in 160k 200k; do
  run "cand-q4-$w" abiray $w "$C7/strata.exe"
  run "base-q4-$w" abiray $w "$B3/strata.exe"
  run "cand-q36-$w" kat $w "$C7/strata-q36.exe"
  run "base-q36-$w" kat $w "$B3/strata-q36.exe"
done
echo ACCEPT7DB_DONE
