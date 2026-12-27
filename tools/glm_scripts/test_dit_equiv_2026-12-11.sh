#!/bin/bash
# Эквивалентность streamed vs resident на Q5 (влезает резидентно): 512x512, seed 42, TE streamed.
set -u
export PATH="/f/CUDA/cuda-13.3/bin:$PATH"
E="C:/Projects/Strata-3060Ti/engine"
BIN="$E/engine-image/strata-image.exe"
M="D:/Strata/models/webmp3"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-11_session/evidence"
mkdir -p "$OUT"
TE="$M/Sakura-TextEncoder-Qwen3VL-8B-Uncensored-4bit-4.68GiB.gguf"
DIT="$M/Sakura-Image-2.1-Turbo-Q5_K_M-4.60GiB.gguf"
VAE="$M/unsloth_vae/qwen_image_2.1_vae_bf16.safetensors"
P="A blue ceramic mug on a wooden table by a window, soft morning light, product photography"
run() {  # mode tag
  "$BIN" --te "$TE" --dit "$DIT" --vae "$VAE" --prompt "$P" --width 512 --height 512 --seed 42 \
         --plan te-released --te-mode streamed --dit-mode "$1" --report "$OUT/dit_$2.json" -o "$OUT/dit_$2.png" \
         > "$OUT/dit_$2.log" 2>&1
  echo "$1 rc=$? $(tail -2 "$OUT/dit_$2.log" | tr '\n' ' ')"
}
run resident res
run streamed str
echo SHA
sha256sum "$OUT/dit_res.png" "$OUT/dit_str.png" 2>/dev/null
cmp -s "$OUT/dit_res.png" "$OUT/dit_str.png" && echo BIT_IDENTICAL || echo DIFFER
echo DIT_EQUIV_DONE
