#!/usr/bin/env bash
# V2c probes on MiniMax-H3: attention chunk budget and attn-type, same clip as the POC (640x384x25, 4 steps, seed 42).
set -u
EXE="C:/Projects/Strata-3060Ti/sd.cpp/build/bin/sd-cli.exe"
DM="D:/Strata/video/minimax/minimax_h3_fl2va_pruned-Q4_K_M.gguf"
VV="D:/Strata/video/minimax/vae/minimax_h3_video_vae_fp16.safetensors"
AV="D:/Strata/video/minimax/vae/minimax_h3_audio_vae_fp32.safetensors"
TE="C:/Strata/video/minimax/Sakura-MiniMax-H3-TextEncoder-Uncensored-Q4_K_M-14.05GiB.gguf"
W="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-12_session/video"
export PATH="/f/CUDA/cuda-13.3/bin:$PATH"
export SD_FFMPEG_PATH="C:/ffmpeg/bin/ffmpeg.exe"
P="A steam train arrives at a sunlit rural station, the camera slowly pushes in, birds fly past, warm afternoon light"
run() {
  local tag="$1"; shift
  local t0=$(date +%s)
  "$EXE" --mode vid_gen --diffusion-model "$DM" --llm "$TE" --vae "$VV" --audio-vae "$AV" \
    --prompt "$P" --width 640 --height 384 --video-frames 25 --fps 24 --steps 4 --cfg-scale 1.0 \
    --seed 42 --backend te=cpu -o "$W/v2c-$tag.webm" "$@" > "$W/v2c-$tag.log" 2>&1
  local rc=$?; local t1=$(date +%s)
  local exec=$(grep -o "DGL execution completed in [0-9.]* s" "$W/v2c-$tag.log" | head -1)
  echo "$tag rc=$rc wall=$((t1-t0))s $exec"
}
run budget3 --diffusion-fa --model-args minimax_h3_attn_chunk_budget=3.0
run attnflash --attn-type diffusion=flash --model-args minimax_h3_attn_chunk_budget=3.0
