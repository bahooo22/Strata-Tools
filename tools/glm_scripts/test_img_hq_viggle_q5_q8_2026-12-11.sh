#!/bin/bash
# IMG-HQ: viggle4_q5 (Q5 resident + TE4) and viggle4_q8 (Q8 streamed + TE8), 512 and 768x1152,
# same prompt/seed as the Q4 reference (vg4_r512.png / vg4_r768.png); PSNR vs Q4 at the end.
set -u
export PATH="/f/CUDA/cuda-13.3/bin:$PATH"
E="C:/Projects/Strata-3060Ti/engine"
BIN="$E/engine-image/strata-image.exe"
M="D:/Strata/models/webmp3"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-11_session/evidence"
TE4="$M/Sakura-TextEncoder-Qwen3VL-8B-Uncensored-4bit-4.68GiB.gguf"
TE8="$M/Sakura-TextEncoder-Qwen3VL-8B-Uncensored-8bit-8.11GiB.gguf"
Q5="$M/viggle4/qwen_image_2.1_turbo_Q5_K_M.gguf"
Q8="$M/viggle4/qwen_image_2.1_turbo_Q8_0.gguf"
VAE="$M/unsloth_vae/qwen_image_2.1_vae_bf16.safetensors"
P="A cartoon sloth mascot waving, flat vector illustration"
one() {  # w h dit te mode tag
  "$BIN" --te "$2" --dit "$1" --vae "$VAE" --prompt "$P" --width "$3" --height "$4" --seed 42 \
         --steps 4 --sigmas dynamic --plan te-released --te-mode streamed --dit-mode "$6" \
         --report "$OUT/hq_$7.json" -o "$OUT/hq_$7.png" > "$OUT/hq_$7.log" 2>&1
  echo "$7 rc=$? $(grep -E '^stage steps' "$OUT/hq_$7.log" | sed 's/.*| //' | cut -c1-190)"
  grep -E "^total" "$OUT/hq_$7.log" | tail -1
}
one "$Q5" "$TE4" 512 512 x resident q5_512
one "$Q5" "$TE4" 768 1152 x resident q5_768
one "$Q8" "$TE8" 512 512 x streamed q8_512
one "$Q8" "$TE8" 768 1152 x streamed q8_768
echo PSNR
for pair in "q8_512 vg4_r512" "q5_512 vg4_r512" "q8_768 vg4_r768" "q5_768 vg4_r768" "q8_512 q5_512"; do
  set -- $pair
  python "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/psnr_png.py" "$OUT/$1.png" "$OUT/$2.png" 2>&1 | \
    sed "s/^/$1 vs $2: /"
done
echo IMG_HQ_DONE
