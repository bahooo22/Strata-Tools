#!/bin/sh
set -u
SCR="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
M="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-06_session/merge-028/metrics"
EXE=G:/tmp/build-q4lite-merge028/strata.exe
PACK=D:/Strata/packs/qwen4-abiray-iq4
TRUNK=D:/Strata/qwen4/trunk-abiray-iq4.gguf
PLE=D:/Strata/models/Abiray/Qwen4-35B-A3B-Uncensored-i1-IQ4_XS.gguf
for i in $(seq 1 120); do
  if ! tasklist //FI "IMAGENAME eq strata.exe" 2>/dev/null | grep -q strata.exe; then break; fi
  sleep 20
done
sleep 5
python -X utf8 "$SCR/qwen4_agent_bench_2026-12-06.py" --exe "$EXE" --pack "$PACK" --trunk "$TRUNK" --ple "$PLE" \
  --tag agent-merge-4096 --out "$M" --ctx 32768 --kv fp16 --chunk 4096 --spec 2 --gen 256 --turns 5
python -X utf8 "$SCR/qwen4_probe_2026-12-05.py" --exe "$EXE" --pack "$PACK" --trunk "$TRUNK" --ple "$PLE" \
  --tag merge-ctx262-p4096 --out "$M" --ctx 262144 --kv q4_0 --chunk 4096 --spec 2 --gen 256 --prompt-tokens 17889
python -X utf8 "$SCR/qwen4_longctx_bench_2026-12-06.py" --mode qwen4 --exe "$EXE" --pack "$PACK" --trunk "$TRUNK" --ple "$PLE" \
  --tag lc-abiray-250k --out "$M" --ctx 262144 --kv q4_0 --chunk 4096 --spec 2 --gen 256 --prompt-tokens 250000
