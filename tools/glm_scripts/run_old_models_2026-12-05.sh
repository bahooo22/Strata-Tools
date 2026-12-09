#!/usr/bin/env bash
# Старые модели (KAT, Huihui) general на candidate q36 и на baseline q36.
set -u
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-05_session/upstream-merge-71/hard"
mkdir -p "$OUT"
cd "$S" || exit 4
CAND="G:/tmp/build-f73230/strata-q36.exe"
BASE="G:/tmp/build-upstream-f73230/strata-q36.exe"
ROOT="C:/Projects/Strata-3060Ti/tmp/wt-f73230dbd/terminal"
export PATH="/c/Users/eXample/AppData/Local/Programs/nodejs:/f/CUDA/cuda-13.3/bin:$PATH"

run() {
  model=$1; prof=$2; exe=$3; tag=$4
  python hard_suite_2026-11-22.py --model "$model" --profile "$prof" --exe "$exe" \
    --server-root "$ROOT" --port 8186 --ctx 32768 --tag "$tag" --out "$OUT/$tag" \
    > "$OUT/$tag.console.log" 2>&1
  echo "$tag rc=$?"
}

run kat-iq4xs general "$CAND" m71-cand-kat-general
run huihui-iq4xs general "$CAND" m71-cand-huihui-general

echo "waiting baseline exe..."
for _ in $(seq 1 80); do
  [ -f "$BASE" ] && break
  sleep 30
done
if [ -f "$BASE" ]; then
  run kat-iq4xs general "$BASE" m71-base-kat-general
  run huihui-iq4xs general "$BASE" m71-base-huihui-general
else
  echo "baseline exe missing: $BASE"
fi
echo "ALL DONE"
