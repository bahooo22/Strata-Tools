#!/bin/sh
# Прогон gguf_expert_sizes.py по четырём живым gguf с лестницами из штатных батников.
# Лестницы - первичник harness/scripts (grep --n-cpu-moe), НЕ мои догадки:
#   run_llama_32k/fast_*.bat        --alias kat-iq4xs   -> G:\Strata+Llama\Models\katcoder (17.862 ГиБ)
#   run_llama_general_{80k,128k}    --alias hauhaucs    -> D:\Strata\models\hauhaucs (17.443 ГиБ)
#   run_llama_heretic-q4km_*.bat    (уже в harness)     -> llmfan46/...heretic-Q4_K_M
#   run_llama_q5_48k/big_64k/smart_* --alias llmfan-q5  -> llmfan46/...MTP-Preserved-Q5_K_S
# Окна 48000 и 81920 взяты из фактических -c в тех же батниках.
S=$(dirname "$0")/gguf_expert_sizes.py
OUT=${1:-/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/gguf-ncmoe-calc.log}
exec > "$OUT" 2>&1
W=32768,48000,65536,81920,98304,131072,163840
# «прочее»: 614.4 = критерий заказчицы (~0.6 ГиБ), 675.0 = живой замер llama-bench-ik-base
# (compute 489.00 + контекст 186.2), 900.0 = середина интервала, который обратная калибровка
# даёт на 96k у KAT и heretic. Третья точка проверяет чувствительность границы к «прочему».
O=${OTHERS:-614.4,675.0,900.0}
M=/d/Strata/models

python -X utf8 "$S" --selftest
echo "rc_selftest=$?"

python -X utf8 "$S" --calc "$M/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf" \
  --windows $W --others $O --note "(KAT IQ4_XS - лестница kat-iq4xs 26/28/28/30/30)" \
  --calib 32768=26,65536=28,81920=28,98304=30,131072=30
echo "rc_kat=$?"

python -X utf8 "$S" --calc "$M/hauhaucs/Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf" \
  --windows $W --others $O --note "(HauhauCS IQ4_XS - лестница general 28/30)" \
  --calib 81920=28,131072=30
echo "rc_hauhaucs=$?"

python -X utf8 "$S" --calc "$M/llmfan46/Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf" \
  --windows $W --others $O --note "(heretic Q4_K_M - лестница heretic-q4km 28/28/30/30/30)" \
  --calib 65536=28,81920=28,98304=30,131072=30,163840=30
echo "rc_heretic=$?"

python -X utf8 "$S" --calc "$M/llmfan46/Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-Q5_K_S.gguf" \
  --windows $W --others $O --note "(llmfan Q5_K_S - лестница llmfan-q5 32 при -ub 2048)" \
  --calib 48000=32,65536=32,81920=32,131072=32
echo "rc_llmfan=$?"
