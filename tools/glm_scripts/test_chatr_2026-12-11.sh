#!/bin/bash
# IMG-CHATR: ChatR BF16 (14.2 ГБ) streamed, 35 шагов, CFG 5, динамические сигмы, 512x512.
set -u
export PATH="/f/CUDA/cuda-13.3/bin:$PATH"
E="C:/Projects/Strata-3060Ti/engine"
BIN="$E/engine-image/strata-image.exe"
M="D:/Strata/models/webmp3"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-11_session/evidence"
TE="$M/Sakura-TextEncoder-Qwen3VL-8B-Uncensored-4bit-4.68GiB.gguf"
DIT="$M/chatr/qwen-image-2.1-step90000-BF16.gguf"
VAE="$M/unsloth_vae/qwen_image_2.1_vae_bf16.safetensors"
P="A cartoon sloth mascot waving, flat vector illustration"
"$BIN" --te "$TE" --dit "$DIT" --vae "$VAE" --prompt "$P" --negative " " --width 512 --height 512 --seed 42 \
       --steps 35 --sigmas dynamic --cfg-scale 5 --plan te-released --te-mode streamed --dit-mode streamed \
       --report "$OUT/chatr_512.json" -o "$OUT/chatr_512.png" > "$OUT/chatr_512.log" 2>&1
echo "rc=$?"
grep -E "^stage (encode|steps|decode)|^total|STRATA-IMAGE" "$OUT/chatr_512.log" | cut -c1-220
echo CHATR_DONE
