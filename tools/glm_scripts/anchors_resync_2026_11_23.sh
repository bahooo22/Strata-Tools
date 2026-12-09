# Пересъём наших якорей на текущем HEAD (q36_engine.cu вырос, номера сместились).
# Только grep -n по указанным файлам; вывод — строка+номер. Ничего не меняем.
set -u
ROOT='C:/Projects/Strata-3060Ti/engine/engine/src'
Q="$ROOT/qwen35/q36_engine.cu"
FA="$ROOT/qwen35/q36_fa.cuh"
EC="$ROOT/core/expert_cache.cpp"
NV="$ROOT/core/nv_defaults.cpp"
IQ="$ROOT/kernels/cuda/iq_kernels.cu"
D8="$ROOT/kernels/cuda/dense_i8_tc.cu"

echo "== HEAD $(git -C 'C:/Projects/Strata-3060Ti/engine' rev-parse --short HEAD)"
echo "== q36_engine.cu ($(wc -l < "$Q") строк)"
grep -n 'cudaMemGetInfo' "$Q"
echo "-- развилка маршрута"
grep -n 'if (T > kGemmT)' "$Q"
grep -n 'q36_fa_shape\|q36_fa_launch\|fa_want' "$Q" | head -12
echo "-- decode"
grep -n 'k_attn_part<<<\|k_attn_merge<<<\|att_rows =\|kChunkCells' "$Q" | head -12
echo "-- форма KV"
grep -n 'enum KvType\|kv_block_bytes' "$Q" | head -8
grep -n 'kv_store\|KV_Q4\|KV_Q8' "$Q" | head -12
echo "-- конвертер fp16"
grep -n 'k_kv_f16_kv' "$Q" | head -6
echo "-- cadence/слоты"
grep -n 'rebalance_every\|FIXED_SLOTS' "$Q" | head -8
echo "-- MTP/spec"
grep -n 'mtp_d\|needs_logits' "$Q" | head -8

echo "== q36_fa.cuh ($(wc -l < "$FA"))"
grep -n 'kHD = \|constexpr int kTile\|k16x32\|k8x32\|k8x16\|k4x16\|q36_fa_launch' "$FA" | head -16

echo "== expert_cache.cpp NVML"
grep -n 'STRATA_EC_NVML_FREE\|nvml_device_free\|VRAM_FREE\|std::min' "$EC" | head -12

echo "== nv_defaults.cpp sm_86"
grep -n 'cc == 86\|86\b\|QFUSE\|L2_PF\|ADAPT_FETCH' "$NV" | head -20

echo "== iq_kernels.cu (дубль-риск и списки форматов)"
grep -n 'vec_dot_q2_K_q8_1\|vec_dot_q3_K_q8_1\|vec_dot_q6_K_q8_1\|STRATA_GU_FMTS\|STRATA_D_FMTS' "$IQ" | head -12

echo "== dense_i8_tc.cu гейты и типы"
grep -n '__CUDA_ARCH__ >=\|current_cc() >=\|dense_i8_tc_type_ok' "$D8" | head -8

echo "== native_expert_parity пары тестов"
grep -n 'native_expert_parity' 'C:/Projects/Strata-3060Ti/engine/engine/CMakeLists.txt' | head -8
