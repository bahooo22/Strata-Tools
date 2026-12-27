#!/bin/bash
# Скачивание VAE (official) и uncensored TE (8bit+4bit) Sakura Qwen-Image-2.1 Turbo в D:/Strata/models/webmp3.
set -u
D="D:/Strata/models/webmp3"
mkdir -p "$D"
base_o="https://huggingface.co/webmp3/Sakura-Qwen-Image-2.1-Turbo-GGUF/resolve/main"
base_u="https://huggingface.co/webmp3/Sakura-Qwen-Image-2.1-Turbo-Uncensored-GGUF/resolve/main"
dl() {  # url out
  [ -f "$2" ] && { echo "HAVE $2 $(stat -c%s "$2")"; return; }
  echo "GET $2"
  curl -L --retry 5 --retry-delay 3 -C - -o "$2" "$1" || echo "FAIL $2"
  echo "DONE $2 $(stat -c%s "$2" 2>/dev/null)"
}
dl "$base_o/qwen_image_2.1_vae_bf16.safetensors" "$D/qwen_image_2.1_vae_bf16.safetensors"
dl "$base_u/Sakura-TextEncoder-Qwen3VL-8B-Uncensored-4bit-4.68GiB.gguf" "$D/Sakura-TextEncoder-Qwen3VL-8B-Uncensored-4bit-4.68GiB.gguf"
dl "$base_u/Sakura-TextEncoder-Qwen3VL-8B-Uncensored-8bit-8.11GiB.gguf" "$D/Sakura-TextEncoder-Qwen3VL-8B-Uncensored-8bit-8.11GiB.gguf"
echo === sha256 ===
cd "$D" && sha256sum qwen_image_2.1_vae_bf16.safetensors Sakura-TextEncoder-Qwen3VL-8B-Uncensored-8bit-8.11GiB.gguf Sakura-TextEncoder-Qwen3VL-8B-Uncensored-4bit-4.68GiB.gguf 2>/dev/null
curl -sL "$base_o/SHA256SUMS" | grep -E "vae|Q8_0|Q5_K_M" || true
echo DL_SAKURA_DONE
