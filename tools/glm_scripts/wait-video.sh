#!/usr/bin/env bash
# VIDEO-MINIMAX: wait for sd-cli build and all 4 MiniMax downloads; print transitions only.
B=C:/Projects/Strata-3060Ti/sd.cpp/build/bin/sd-cli.exe
F1=D:/Strata/video/minimax/minimax_h3_fl2va_pruned-Q4_K_M.gguf
F2=D:/Strata/video/minimax/vae/minimax_h3_video_vae_fp16.safetensors
F3=D:/Strata/video/minimax/vae/minimax_h3_audio_vae_fp32.safetensors
F4=G:/Strata/video/minimax/Sakura-MiniMax-H3-TextEncoder-Uncensored-Q4_K_M-14.05GiB.gguf
sz() { stat -c %s "$1" 2>/dev/null || echo 0; }
exe=0 dl=0
for i in $(seq 1 720); do
  [ $exe = 0 ] && [ -f "$B" ] && { exe=1; echo "BUILD-DONE $(date +%H:%M:%S) $(stat -c %s "$B")"; }
  if [ $dl = 0 ] && [ "$(sz $F1)" = 11420663904 ] && [ "$(sz $F2)" = 5207808496 ] && [ "$(sz $F3)" = 605254808 ] && [ "$(sz $F4)" = 15084123104 ]; then
    dl=1; echo "DL-DONE $(date +%H:%M:%S)"
  fi
  [ $exe = 1 ] && [ $dl = 1 ] && { echo "ALL-READY"; exit 0; }
  sleep 15
done
echo "WAIT-TIMEOUT exe=$exe dl=$dl f1=$(sz $F1) f4=$(sz $F4)"
exit 1
