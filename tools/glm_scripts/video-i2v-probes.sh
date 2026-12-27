#!/usr/bin/env bash
set -u
W="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-12_session/video"
export PATH="/f/CUDA/cuda-13.3/bin:$PATH"
export SD_FFMPEG_PATH="C:/ffmpeg/bin/ffmpeg.exe"
EXE="C:/Projects/Strata-3060Ti/sd.cpp/build/bin/sd-cli.exe"
P="A steam train arrives at a sunlit rural station, the camera slowly pushes in"
# 1) MiniMax-H3 native i2av (first frame, video+audio)
t0=$(date +%s)
"$EXE" --mode vid_gen --diffusion-model D:/Strata/video/minimax/minimax_h3_fl2va_pruned-Q4_K_M.gguf \
  --llm C:/Strata/video/minimax/Sakura-MiniMax-H3-TextEncoder-Uncensored-Q4_K_M-14.05GiB.gguf \
  --vae D:/Strata/video/minimax/vae/minimax_h3_video_vae_fp16.safetensors \
  --audio-vae D:/Strata/video/minimax/vae/minimax_h3_audio_vae_fp32.safetensors \
  --prompt "$P" --width 640 --height 384 --video-frames 25 --fps 24 --steps 4 --cfg-scale 1.0 \
  --seed 42 --backend te=cpu --diffusion-fa -i "$W/i2v-first-640x384.png" \
  -o "$W/i2v-minimax.webm" > "$W/i2v-minimax.log" 2>&1
rc=$?; t1=$(date +%s)
echo "minimax-i2v rc=$rc wall=$((t1-t0))s $(grep -o 'DGL execution completed in [0-9.]* s' "$W/i2v-minimax.log" | head -1)"
# 2) LTX-2.5 DGL image-to-audio-video (512x288x25, 8 steps)
S="C:/Projects/Strata-3060Ti/sd.cpp/src/dgl-templates/ltx2/ltx-2-5-dev-img2video.dgl"
t0=$(date +%s)
"$EXE" -M dgl --script "$S" \
  --dgl-arg model_path=C:/Strata/video/ltx/ltx25_uncensored_v1.1-Q8_0.gguf \
  --dgl-arg text_path=D:/Strata/video/ltx/gemma4_12b_ltx25_uncensored-Q4_K_M.gguf \
  --dgl-arg vae_path=C:/Strata/video/ltx/vae/ltx25_video_vae_conv_bf16.safetensors \
  --dgl-arg audio_vae_path=C:/Strata/video/ltx/vae/ltx25_uncensored_audio_vae.safetensors \
  --dgl-arg first_frame_path="$W/i2v-first-512x288.png" \
  --dgl-arg output_path="$W/i2v-ltx_%05d.avi" \
  --dgl-arg prompt="$P" --dgl-arg width=512 --dgl-arg height=288 --dgl-arg frames=25 \
  --dgl-arg fps=24 --dgl-arg steps=8 --dgl-arg cfg_scale=3.0 --dgl-arg strength=0.75 --dgl-arg seed=42 \
  > "$W/i2v-ltx.log" 2>&1
rc=$?; t1=$(date +%s)
echo "ltx-i2v rc=$rc wall=$((t1-t0))s"
