#!/bin/bash
# Q8 streamed на 8 ГиБ: 3x512 (fast), 768x1152, 1024x1024. TE 4bit streamed, plan te-released.
set -u
export PATH="/f/CUDA/cuda-13.3/bin:$PATH"
E="C:/Projects/Strata-3060Ti/engine"
BIN="$E/engine-image/strata-image.exe"
M="D:/Strata/models/webmp3"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-11_session/evidence"
mkdir -p "$OUT"
TE="$M/Sakura-TextEncoder-Qwen3VL-8B-Uncensored-4bit-4.68GiB.gguf"
DIT="$M/Sakura-Image-2.1-Turbo-Q8_0-7.07GiB.gguf"
VAE="$M/unsloth_vae/qwen_image_2.1_vae_bf16.safetensors"
P="A cartoon sloth mascot waving, flat vector illustration"
one() {  # w h tag
  "$BIN" --te "$TE" --dit "$DIT" --vae "$VAE" --prompt "$P" --width "$1" --height "$2" --seed 42 \
         --plan te-released --te-mode streamed --dit-mode streamed --report "$OUT/q8_$3.json" -o "$OUT/q8_$3.png" \
         > "$OUT/q8_$3.log" 2>&1
  echo "$3 rc=$? $(tail -2 "$OUT/q8_$3.log" | tr '\n' ' ')"
}
for i in 1 2 3; do one 512 512 "fast$i"; done
one 768 1152 big
one 1024 1024 square
echo DIT_Q8_DONE
