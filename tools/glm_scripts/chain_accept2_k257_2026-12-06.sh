#!/bin/sh
set -u
SCR="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
M="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-06_session/merge-028/metrics"
SRV=C:/Projects/Strata-3060Ti/tmp/wt-df2-newcore/terminal
EXE2=G:/tmp/build-df2-newcore/strata.exe
PACK=D:/Strata/packs/qwen4-abiray-iq4
TRUNK=D:/Strata/qwen4/trunk-abiray-iq4.gguf
PLE=D:/Strata/models/Abiray/Qwen4-35B-A3B-Uncensored-i1-IQ4_XS.gguf
for i in $(seq 1 90); do if ! tasklist //FI "IMAGENAME eq strata.exe" 2>/dev/null | grep -q strata.exe; then break; fi; sleep 20; done
sleep 5
touch E:/tmp/dummy-vocab.bin
for r in 1 2 3; do
python -X utf8 "$SCR/qwen4_agent_bench_2026-12-06.py" --server-root "$SRV" --exe "$EXE2" --pack "$PACK" --trunk "$TRUNK" --ple "$PLE" --tag "K25b-auto-r$r" --out "$M" --ctx 32768 --kv auto --chunk 4096 --spec 6 --gen 256 --turns 5 --drafting dflash2 --draft-conf-auto --spec-auto --draft-pack "C:/Strata/packs/qwen4-dflash2/qwen4-dflash2-q4.pack" --env STRATA_DF2_HEAD=native --extra=--mtp-draft-vocab --extra=E:/tmp/dummy-vocab.bin
done
python -X utf8 "$SCR/qwen4_probe_2026-12-05.py" --server-root "$SRV" --exe "$EXE2" --pack "$PACK" --trunk "$TRUNK" --ple "$PLE" --tag K7b-kvauto-200k --out "$M" --ctx 204800 --kv auto --chunk 4096 --spec 2 --gen 256 --prompt-tokens 17889
python -X utf8 "$SCR/qwen4_probe_2026-12-05.py" --server-root "$SRV" --exe "$EXE2" --pack "$PACK" --trunk "$TRUNK" --ple "$PLE" --tag FULL160-df2auto --out "$M" --ctx 163840 --kv auto --chunk 4096 --spec 6 --gen 256 --prompt-tokens 17889 --drafting dflash2 --draft-conf-auto --spec-auto --draft-pack "C:/Strata/packs/qwen4-dflash2/qwen4-dflash2-q4.pack" --env STRATA_DF2_HEAD=native --arg=--mtp-draft-vocab --arg=E:/tmp/dummy-vocab.bin
python -X utf8 "$SCR/qwen4_probe_2026-12-05.py" --server-root "$SRV" --exe "$EXE2" --pack "$PACK" --trunk "$TRUNK" --ple "$PLE" --tag FULL200-df2auto --out "$M" --ctx 204800 --kv auto --chunk 4096 --spec 6 --gen 256 --prompt-tokens 17889 --drafting dflash2 --draft-conf-auto --spec-auto --draft-pack "C:/Strata/packs/qwen4-dflash2/qwen4-dflash2-q4.pack" --env STRATA_DF2_HEAD=native --arg=--mtp-draft-vocab --arg=E:/tmp/dummy-vocab.bin
echo ACCEPT2_DONE
