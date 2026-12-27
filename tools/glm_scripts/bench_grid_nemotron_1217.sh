#!/bin/bash
# bench_grid_nemotron_1217.sh — цепочка замеров Nemotron (--cuda) на окнах 4096..204800.
# Запускать фоном: ( bash bench_grid_nemotron_1217.sh ; touch grid.done ) & echo launched # bg-ok
D="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-17_session/nemotron"
EXE="F:/tmp/strata-nemotron-bench.exe"
GGUF='D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf'
for n in 4096 16384 32768 163840 204800; do
  if [ -e "$D/bench$n.done" ]; then echo "skip $n"; continue; fi
  rm -f "$D/bench$n.done" "$D/bench$n.log"
  ctx=$((n + 256))
  echo "start $n ctx=$ctx $(date +%H:%M:%S)"
  cmd //c "set PATH=F:\CUDA\cuda-13.3\bin;%PATH% && $EXE --model $GGUF --prompt-ids-file E:\\eXample\\Documents\\Source\\Github\\_work_with_llm\\glm\\2026-12-17_session\\nemotron\\prompt$n.txt --cuda --max-ctx $ctx --max-new 4 --timing" > "$D/bench$n.log" 2>&1
  echo "rc=$?" >> "$D/bench$n.log"
  touch "$D/bench$n.done"
  echo "done $n $(date +%H:%M:%S): $(grep 'prompt total' "$D/bench$n.log" | tail -1)"
done
echo ALLDONE
