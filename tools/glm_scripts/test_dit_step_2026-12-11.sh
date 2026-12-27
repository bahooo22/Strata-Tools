#!/bin/bash
# Precheck без TE/VAE: открытие Q8 streamed + побитовое сравнение Q5 resident/streamed на синтетических входах.
set -u
export PATH="/f/CUDA/cuda-13.3/bin:$PATH"
E="C:/Projects/Strata-3060Ti/engine"
BIN="$E/engine-image/strata-dit-step.exe"
M="D:/Strata/models/webmp3"
EV="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-11_session/evidence"
IN="$EV/dit_inputs"
OUT="$EV/dit_step"
rm -rf "$OUT"; mkdir -p "$OUT"
run() {  # dit mode tag
  QI21_DIT_MODE="$2" "$BIN" "$1" "$OUT/$3" "$IN" --repeat 2 > "$OUT/$3.log" 2>&1
  echo "$3 rc=$? $(grep -E '^(open|DIT-STEP)' "$OUT/$3.log" | tr '\n' ' ' | cut -c1-260)"
}
Q5="$M/Sakura-Image-2.1-Turbo-Q5_K_M-4.60GiB.gguf"
Q8="$M/Sakura-Image-2.1-Turbo-Q8_0-7.07GiB.gguf"
run "$Q5" resident q5_res
run "$Q5" streamed q5_str
run "$Q8" streamed q8_str
a=$(find "$OUT/q5_res" -name vel.bin | head -1)
b=$(find "$OUT/q5_str" -name vel.bin | head -1)
echo "vel: $a | $b"
[ -n "$a" ] && [ -n "$b" ] && { cmp -s "$a" "$b" && echo VEL_BIT_IDENTICAL || echo VEL_DIFFER; }
grep -h "weights" "$OUT/q8_str.log" | head -2
echo DIT_STEP_DONE
