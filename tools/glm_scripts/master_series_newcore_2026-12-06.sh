#!/bin/sh
set -u
SCR="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
M="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-06_session/merge-028/metrics"
EXE=G:/tmp/build-q4lite-merge028/strata.exe
EXE2=G:/tmp/build-df2-newcore/strata.exe
PACK=D:/Strata/packs/qwen4-abiray-iq4
TRUNK=D:/Strata/qwen4/trunk-abiray-iq4.gguf
PLE=D:/Strata/models/Abiray/Qwen4-35B-A3B-Uncensored-i1-IQ4_XS.gguf
T=/tmp/qwen36-tokenizer-unused
wait_gpu() { for i in $(seq 1 240); do if ! tasklist //FI "IMAGENAME eq strata.exe" 2>/dev/null | grep -q strata.exe; then return 0; fi; sleep 20; done; return 1; }
wait_gpu || exit 5
# ждать сборку df2-newcore (появление exe новее старта), макс 60 мин
for i in $(seq 1 180); do [ -f "$EXE2" ] && break; sleep 20; done
# S7: spec 6 без DF2 (32k)
python -X utf8 "$SCR/qwen4_probe_2026-12-05.py" --exe "$EXE" --pack "$PACK" --trunk "$TRUNK" --ple "$PLE" --tag S7-spec6-32k --out "$M" --ctx 32768 --kv fp16 --chunk 4096 --spec 6 --gen 256
# S4: kv q4_0 на 32k
python -X utf8 "$SCR/qwen4_probe_2026-12-05.py" --exe "$EXE" --pack "$PACK" --trunk "$TRUNK" --ple "$PLE" --tag S4-kvq40-32k --out "$M" --ctx 32768 --kv q4_0 --chunk 4096 --spec 2 --gen 256
# S5: chunk 1024 на 200k
python -X utf8 "$SCR/qwen4_probe_2026-12-05.py" --exe "$EXE" --pack "$PACK" --trunk "$TRUNK" --ple "$PLE" --tag S5-ch1024-200k --out "$M" --ctx 204800 --kv q4_0 --chunk 1024 --spec 2 --gen 256 --prompt-tokens 17889
# S6: vram-reserve 512 на 200k
python -X utf8 "$SCR/qwen4_probe_2026-12-05.py" --exe "$EXE" --pack "$PACK" --trunk "$TRUNK" --ple "$PLE" --tag S6-reserve512-200k --out "$M" --ctx 204800 --kv q4_0 --chunk 4096 --spec 2 --gen 256 --prompt-tokens 17889 --arg=--vram-reserve-mib --arg=512
# S2: conversation-cache 4096 (агент)
python -X utf8 "$SCR/qwen4_agent_bench_2026-12-06.py" --exe "$EXE" --pack "$PACK" --trunk "$TRUNK" --ple "$PLE" --tag S2-cache4096-agent --out "$M" --ctx 32768 --kv fp16 --chunk 4096 --spec 2 --gen 256 --turns 5 --extra=--conversation-cache-mib --extra=4096 --extra=--prompt-cache-every --extra=512 --extra=--prompt-cache-tail
# K6: learned profile (save -> повторный старт тем же профилем)
python -X utf8 "$SCR/qwen4_probe_2026-12-05.py" --exe "$EXE" --pack "$PACK" --trunk "$TRUNK" --ple "$PLE" --tag K6a-learn-save --out "$M" --ctx 32768 --kv fp16 --chunk 4096 --spec 2 --gen 64 --save-profile D:/Strata/qwen4-learned.bin
python -X utf8 "$SCR/qwen4_probe_2026-12-05.py" --exe "$EXE" --pack "$PACK" --trunk "$TRUNK" --ple "$PLE" --tag K6b-learned --out "$M" --ctx 32768 --kv fp16 --chunk 4096 --spec 2 --gen 64
# needle-эталон q36 (KAT) на 158k
python -X utf8 "$SCR/qwen4_longctx_bench_2026-12-06.py" --mode q36 --exe "G:/tmp/build-f73230/strata-q36.exe" --arch qwen35moe --tokenizer "D:/Strata/packs/qwen36-iq4xs/tokenizer" --trunk "D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf" --tag lc-q36-kat-158k --out "$M" --ctx 204800 --chunk 2048 --spec 2 --gen 256 --prompt-tokens 158000
# DF2 на новом ядре: 200k smoke
[ -f "$EXE2" ] && touch E:/tmp/dummy-vocab.bin && python -X utf8 "$SCR/qwen4_probe_2026-12-05.py" --exe "$EXE2" --pack "$PACK" --trunk "$TRUNK" --ple "$PLE" --tag DF2-200k-smoke --out "$M" --ctx 204800 --kv q4_0 --chunk 4096 --spec 6 --gen 64 --prompt-tokens 17889 --env STRATA_DF2_HEAD=native --drafting dflash2 --draft-pack "C:/Strata/packs/qwen4-dflash2/qwen4-dflash2-q4.pack" --arg=--mtp-draft-vocab --arg=E:/tmp/dummy-vocab.bin
echo SERIES_DONE
