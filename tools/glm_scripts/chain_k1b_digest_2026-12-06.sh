#!/bin/sh
set -u
SCR="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
M="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-06_session/merge-028/metrics"
P="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-06_session/dflash2-port/probe"
EXE=G:/tmp/build-q4lite-merge028/strata.exe
for i in $(seq 1 150); do
  if ! tasklist //FI "IMAGENAME eq strata.exe" 2>/dev/null | grep -q strata.exe; then break; fi
  sleep 20
done
sleep 5
python -X utf8 "$SCR/qwen4_agent_bench_2026-12-06.py" --exe "$EXE" --pack D:/Strata/packs/qwen4-abiray-iq4 --trunk D:/Strata/qwen4/trunk-abiray-iq4.gguf --ple D:/Strata/models/Abiray/Qwen4-35B-A3B-Uncensored-i1-IQ4_XS.gguf \
  --tag k1b-cache12-e512-tail --out "$P" --ctx 32768 --kv fp16 --chunk 4096 --spec 2 --gen 256 --turns 5 \
  --extra=--prompt-cache --extra=12 --extra=--prompt-cache-every --extra=512 --extra=--prompt-cache-tail
python -X utf8 "$SCR/digest_2026-12-06.py"
