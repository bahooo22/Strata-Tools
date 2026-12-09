#!/bin/bash
set -u
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-06_session/k2b"
mkdir -p "$OUT"
COMMON=(--pack "D:/Strata/packs/qwen4-abiray-iq4" --trunk "D:/Strata/qwen4/trunk-abiray-iq4.gguf"
  --ple "D:/Strata/models/Abiray/Qwen4-35B-A3B-Uncensored-i1-IQ4_XS.gguf" --exe "G:/tmp/build-k2b-df2/strata.exe"
  --server-root "C:/Projects/Strata-3060Ti/tmp/wt-k2b-df2/terminal"
  --drafting dflash2 --draft-pack "C:/Strata/packs/qwen4-dflash2/qwen4-dflash2-q4-selq4.pack" --draft-conf-auto
  --kv q4_0 --chunk 4096 --prompt-tokens 26000 --gen 256 --out "$OUT")
python -X utf8 "$S/qwen4_probe_2026-12-05.py" "${COMMON[@]}" --ctx 163840 --port 8190 --tag FULL160-k2b | tee -a "$OUT/full.log"
python -X utf8 "$S/qwen4_probe_2026-12-05.py" "${COMMON[@]}" --ctx 204800 --port 8190 --tag FULL200-k2b | tee -a "$OUT/full.log"
