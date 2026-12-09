# Состояние двух деревьев Strata: HEAD, длина q36_engine.cu, наличие маркеров чужих правок.
# Только чтение git + grep. Вывод — таблица, ничего не печатаем из секретов.
set -u
C_WIN='C:/Projects/Strata-3060Ti/engine'
E_WIN='E:/eXample/Documents/Source/Github/Strata-3060Ti/engine'

for ROOT in "$C_WIN" "$E_WIN"; do
  F="$ROOT/engine/src/qwen35/q36_engine.cu"
  echo "=== root=$ROOT"
  if [ ! -d "$ROOT" ]; then echo "  dir: OTSUTSTVUET"; continue; fi
  echo "  HEAD: $(git -C "$ROOT" rev-parse --short HEAD 2>&1)"
  echo "  branch: $(git -C "$ROOT" rev-parse --abbrev-ref HEAD 2>&1)"
  echo "  status dirty paths: $(git -C "$ROOT" status --porcelain 2>&1 | wc -l)"
  echo "  ahead/behind vs origin: $(git -C "$ROOT" rev-list --left-right --count origin/main...HEAD 2>&1)"
  if [ -f "$F" ]; then
    echo "  q36_engine.cu lines: $(wc -l < "$F")"
    for MARK in fwht256_row kv_store 'KvMode' 'STRATA_Q36_NVML_FREE' nvml kv_block_bytes 'STRATA_Q36_MTP_SAMPLED' peer_device 'if (T > kGemmT)' k_attn_part16 low_vram_rules wddm_vram_safety_floor STRATA_SM86_DOWN_WS dense_i8_tc_supported; do
      printf '  marker %-28s hits=%s\n' "$MARK" "$(grep -c -F -- "$MARK" "$F" 2>/dev/null)"
    done
  else
    echo "  q36_engine.cu: NET"
  fi
  echo "  nv_defaults.cpp lines: $(wc -l < "$ROOT/engine/src/core/nv_defaults.cpp" 2>/dev/null || echo NET)"
  echo "  generate.cpp lines: $(wc -l < "$ROOT/engine/src/program/generate.cpp" 2>/dev/null || echo NET)"
  echo "  dense_i8_tc.cu gate: $(grep -n '__CUDA_ARCH__ >=' "$ROOT/engine/src/kernels/cuda/dense_i8_tc.cu" 2>/dev/null | head -3)"
  echo "  merge-base vs 45f1b46a0: $(git -C "$ROOT" merge-base --is-ancestor 45f1b46a0 HEAD 2>&1 && echo ancestor-yes || echo ancestor-no-or-unknown)"
  echo "  log -1 subject: $(git -C "$ROOT" log -1 --pretty=%s 2>&1)"
done
