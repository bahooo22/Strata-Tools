#!/bin/bash
# IMG-VIGGLE4: Viggle 4-step DMD: 4 шага (uniform sigmas), Q4 resident и streamed; 512/768.
set -u
export PATH="/f/CUDA/cuda-13.3/bin:$PATH"
E="C:/Projects/Strata-3060Ti/engine"
BIN="$E/engine-image/strata-image.exe"
M="D:/Strata/models/webmp3"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-11_session/evidence"
TE="$M/Sakura-TextEncoder-Qwen3VL-8B-Uncensored-4bit-4.68GiB.gguf"
DIT="$M/viggle4/qwen_image_2.1_turbo_Q4_K_M.gguf"
VAE="$M/unsloth_vae/qwen_image_2.1_vae_bf16.safetensors"
P="A cartoon sloth mascot waving, flat vector illustration"
one() {  # w h mode tag
  "$BIN" --te "$TE" --dit "$DIT" --vae "$VAE" --prompt "$P" --width "$1" --height "$2" --seed 42 \
         --steps 4 --sigmas dynamic --plan te-released --te-mode streamed --dit-mode "$3" \
         --report "$OUT/vg4_$4.json" -o "$OUT/vg4_$4.png" > "$OUT/vg4_$4.log" 2>&1
  echo "$4 rc=$? $(grep -E '^stage steps' "$OUT/vg4_$4.log" | sed 's/.*| //' | cut -c1-190)"
  grep -E "^total|STRATA-IMAGE" "$OUT/vg4_$4.log" | tail -2
}
one 512 512 resident r512
one 512 512 streamed s512
one 768 1152 resident r768
echo VIGGLE4_DONE
