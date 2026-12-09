#!/bin/bash
# Проверка трёх новых bat помощницы (этап J): эталонный bat, таблицы llama_grid.py,
# существование SERVER/MODEL, ограничение ubatch в коде llama-master.
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
S="C:/Projects/Strata-3060Ti"

echo "== 1. эталонный bat 128k (-fa on), из которого копировали =="
ls -l "$S/harness/scripts/" | grep -i heretic
echo
echo "--- рабочая строка эталона 128k ---"
grep -n "SERVER\|MODEL\|alias\|c 131072\|ncpu\|n-cpu-moe\|ub \|b 2048" "$S/harness/scripts/run_llama_heretic-q4km_128k.bat" | head -20

echo
echo "== 2. таблицы llama_grid.py: CTX / CHARS / NCMOE / UB / families =="
grep -n "^CTX\|^CHARS\|^NCMOE\|^UB\|^FAM\|110k\|122k\|nofa\|no_fa" "$G/scripts/llama_grid.py" | head -30

echo
echo "== 3. существуют ли SERVER и MODEL =="
for f in "$S/llama-master/build-master/bin/llama-server.exe" \
         "E:/eXample/Documents/Source/Github/Fork/llama-master/build-master/bin/llama-server.exe" \
         "D:/Strata/models/llmfan46/Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf"; do
  if [ -e "$f" ]; then echo "ЕСТЬ: $f"; else echo "НЕТ:  $f"; fi
done

echo
echo "== 4. ограничение ubatch в llama-master (ищем min по batch) =="
LM="E:/eXample/Documents/Source/Github/Fork/llama-master"
[ -d "$LM" ] || LM="$S/llama-master"
echo "корень llama: $LM"
grep -rn "n_ubatch > " "$LM/common/arg.cpp" "$LM/common/common.cpp" "$LM/src/llama.cpp" 2>/dev/null | head -10
