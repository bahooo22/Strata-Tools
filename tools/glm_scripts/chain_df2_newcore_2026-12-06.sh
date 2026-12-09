#!/bin/sh
set -u
SCR="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
M="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-06_session/dflash2-port/probe"
# ждать конца HumanEval (нет strata.exe и нет python -m serve)
for i in $(seq 1 200); do
  busy=$(tasklist //FI "IMAGENAME eq strata.exe" 2>/dev/null | grep -c strata.exe)
  [ "$busy" = "0" ] && break
  sleep 30
done
sleep 10
# сборка df2-newcore
cmd //c "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\build_q4lite_df2newcore_2026-12-06.bat" >> "$M/../build-df2-newcore.log" 2>&1
echo "build rc=$?"
ls -la G:/tmp/build-df2-newcore/strata.exe 2>/dev/null
touch /e/tmp/dummy-vocab.bin 2>/dev/null || true
# smoke DF2 на новом ядре
python -X utf8 "$SCR/qwen4_probe_2026-12-05.py" --exe G:/tmp/build-df2-newcore/strata.exe \
  --pack D:/Strata/packs/qwen4-abiray-iq4 --trunk D:/Strata/qwen4/trunk-abiray-iq4.gguf \
  --ple D:/Strata/models/Abiray/Qwen4-35B-A3B-Uncensored-i1-IQ4_XS.gguf \
  --tag df2-newcore-smoke --out "$M" --ctx 32768 --kv fp16 --chunk 4096 --spec 6 --gen 64 \
  --env STRATA_DF2_HEAD=native --drafting dflash2 --draft-pack "C:/Strata/packs/qwen4-dflash2/qwen4-dflash2-q4.pack" \
  --arg=--mtp-draft-vocab --arg=E:/tmp/dummy-vocab.bin
