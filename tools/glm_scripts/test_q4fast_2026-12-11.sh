#!/bin/bash
# IMG-Q4FAST: Q4 resident 512 / 768x1152 / 1024; время, VRAM; PSNR 512 к Q8 (fc? нет - к q8_fast1).
set -u
export PATH="/f/CUDA/cuda-13.3/bin:$PATH"
E="C:/Projects/Strata-3060Ti/engine"
BIN="$E/engine-image/strata-image.exe"
M="D:/Strata/models/webmp3"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-11_session/evidence"
TE="$M/Sakura-TextEncoder-Qwen3VL-8B-Uncensored-4bit-4.68GiB.gguf"
DIT="$M/Sakura-Image-2.1-Turbo-Q4_K_M-3.77GiB.gguf"
VAE="$M/unsloth_vae/qwen_image_2.1_vae_bf16.safetensors"
P="A cartoon sloth mascot waving, flat vector illustration"
one() {  # w h tag
  "$BIN" --te "$TE" --dit "$DIT" --vae "$VAE" --prompt "$P" --width "$1" --height "$2" --seed 42 \
         --plan te-released --te-mode streamed --dit-mode resident \
         --report "$OUT/q4_$3.json" -o "$OUT/q4_$3.png" > "$OUT/q4_$3.log" 2>&1
  echo "$3 rc=$? $(grep -E '^stage steps' "$OUT/q4_$3.log" | sed 's/.*| //' | cut -c1-180)"
  grep -E "^total|STRATA-IMAGE" "$OUT/q4_$3.log" | tail -2
}
one 512 512 fast512
one 768 1152 big
one 1024 1024 square
echo -n "PSNR 512 (Q4 vs Q8): "; "$E/terminal/.venv/Scripts/python.exe" -X utf8 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/psnr_png.py" "$OUT/q8_fast1.png" "$OUT/q4_fast512.png" 2>&1 | tail -1
echo Q4FAST_DONE
