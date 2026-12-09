#!/bin/sh
set -u
SCR="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
M="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-06_session/merge-028/metrics"
EV="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-05_session/upstream-merge-71/q4cmp/evals"
EXE=G:/tmp/build-q4lite-merge028/strata.exe
EXE2=G:/tmp/build-df2-newcore/strata.exe
PACK=D:/Strata/packs/qwen4-abiray-iq4
TRUNK=D:/Strata/qwen4/trunk-abiray-iq4.gguf
PLE=D:/Strata/models/Abiray/Qwen4-35B-A3B-Uncensored-i1-IQ4_XS.gguf
for i in $(seq 1 120); do if ! tasklist //FI "IMAGENAME eq strata.exe" 2>/dev/null | grep -q strata.exe; then break; fi; sleep 20; done
sleep 5
# K2: DF2 conf 0.35 / spec 4 на 200k (user_args)
touch E:/tmp/dummy-vocab.bin
python -X utf8 "$SCR/qwen4_probe_2026-12-05.py" --exe "$EXE2" --pack "$PACK" --trunk "$TRUNK" --ple "$PLE" --tag K2-df2-conf035-200k --out "$M" --ctx 204800 --kv q4_0 --chunk 4096 --spec 6 --gen 256 --prompt-tokens 17889 --env STRATA_DF2_HEAD=native --drafting dflash2 --draft-pack "C:/Strata/packs/qwen4-dflash2/qwen4-dflash2-q4.pack" --arg=--mtp-draft-vocab --arg=E:/tmp/dummy-vocab.bin --user-arg=--draft-conf --user-arg=0.35 --user-arg=--spec --user-arg=4
# needle q36 на его максимуме 70k
python -X utf8 "$SCR/qwen4_longctx_bench_2026-12-06.py" --mode q36 --exe "G:/tmp/build-f73230/strata-q36.exe" --arch qwen35moe --tokenizer "D:/Strata/packs/qwen36-iq4xs/tokenizer" --trunk "D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf" --tag lc-q36-kat-70k --out "$M" --ctx 74000 --chunk 2048 --spec 2 --gen 256 --prompt-tokens 70000
# HumanEval Qwen4 с max_new 1600 (trim)
python -X utf8 "$SCR/qwen4_humaneval_2026-12-05.py" --exe "$EXE" --pack "$PACK" --trunk "$TRUNK" --ple "$PLE" --tag abiray-he1600 --max-new 1600 --out "$EV"
python -X utf8 "$SCR/qwen4_humaneval_2026-12-05.py" --exe "$EXE" --pack D:/Strata/packs/qwen4-heretic-iq4 --trunk C:/qwen4/trunk-heretic-iq4.gguf --ple D:/Strata/models/mondk/Qwen4-35B-A3B-Heretic-IQ4_XS.gguf --tag heretic-he1600 --max-new 1600 --out "$EV"
echo CHAIN_DONE
