#!/bin/bash
# IMG-FBC: 512x512 full vs tau in {0.02,0.05,0.1}: время шагов и PSNR к полному.
set -u
export PATH="/f/CUDA/cuda-13.3/bin:$PATH"
E="C:/Projects/Strata-3060Ti/engine"
BIN="$E/engine-image/strata-image.exe"
M="D:/Strata/models/webmp3"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-11_session/evidence"
TE="$M/Sakura-TextEncoder-Qwen3VL-8B-Uncensored-4bit-4.68GiB.gguf"
DIT="$M/Sakura-Image-2.1-Turbo-Q8_0-7.07GiB.gguf"
VAE="$M/unsloth_vae/qwen_image_2.1_vae_bf16.safetensors"
P="A cartoon sloth mascot waving, flat vector illustration"
run() {  # tau tag
  "$BIN" --te "$TE" --dit "$DIT" --vae "$VAE" --prompt "$P" --width 512 --height 512 --seed 42 \
         --plan te-released --te-mode streamed --dit-mode streamed --fcache "$1" \
         --report "$OUT/fc_$2.json" -o "$OUT/fc_$2.png" > "$OUT/fc_$2.log" 2>&1
  echo "$2 rc=$? $(grep -E '^stage steps' "$OUT/fc_$2.log" | sed 's/.*| //' | cut -c1-140)"
}
run off off
for t in 0.02 0.05 0.1; do run "$t" "$t"; done
echo PSNR
for t in 0.02 0.05 0.1; do echo -n "$t: "; "$E/terminal/.venv/Scripts/python.exe" -X utf8 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/psnr_png.py" "$OUT/fc_off.png" "$OUT/fc_$t.png"; done
echo FCACHE_DONE
