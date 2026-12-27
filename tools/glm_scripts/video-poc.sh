#!/usr/bin/env bash
# VIDEO-MINIMAX POC: one 640x384x25 4-step MiniMax-H3 run on the separate sd-cli build, with a VRAM trace.
# Usage: bash video-poc.sh [prompt] [out.webm]
set -u
EXE="C:/Projects/Strata-3060Ti/sd.cpp/build/bin/sd-cli.exe"
DM="D:/Strata/video/minimax/minimax_h3_fl2va_pruned-Q4_K_M.gguf"
VV="D:/Strata/video/minimax/vae/minimax_h3_video_vae_fp16.safetensors"
AV="D:/Strata/video/minimax/vae/minimax_h3_audio_vae_fp32.safetensors"
TE="C:/Strata/video/minimax/Sakura-MiniMax-H3-TextEncoder-Uncensored-Q4_K_M-14.05GiB.gguf"
PROMPT="${1:-A steam train arrives at a sunlit rural station, the camera slowly pushes in, birds fly past, warm afternoon light}"
OUT="${2:-E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-12_session/video/poc-640x384-25.webm}"
W="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-12_session/video"
for f in "$EXE" "$DM" "$VV" "$AV" "$TE"; do [ -f "$f" ] || { echo "MISSING $f"; exit 2; }; done
export PATH="/f/CUDA/cuda-13.3/bin:$PATH"
export SD_FFMPEG_PATH="C:/ffmpeg/bin/ffmpeg.exe"
nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu --format=csv,noheader,nounits -l 5 > "$W/vram-trace.csv" 2>/dev/null &
SMI=$!
t0=$(date +%s)
"$EXE" --mode vid_gen --diffusion-model "$DM" --llm "$TE" --vae "$VV" --audio-vae "$AV" \
  --prompt "$PROMPT" --width 640 --height 384 --video-frames 25 --fps 24 --steps 4 --cfg-scale 1.0 \
  --seed 42 --backend te=cpu --diffusion-fa -o "$OUT" > "$W/poc.log" 2>&1
rc=$?
t1=$(date +%s)
kill $SMI 2>/dev/null
echo "rc=$rc seconds=$((t1-t0))"
ls -la "$OUT" 2>/dev/null
tail -n 5 "$W/poc.log"
exit $rc
