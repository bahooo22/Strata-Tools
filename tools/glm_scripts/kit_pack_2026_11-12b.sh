#!/usr/bin/env bash
# Упаковка комплекта с явными путями к живым носителям сборки.
# pack_kit.ps1 по дефолту подставляет llama-kit\build-kit, а llama лежит в build-kit-cold -> rc=2.
set -u
R="C:/Projects/Strata-3060Ti"
OUTLOG="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-12_session"
SB="$R/engine/build-kit"
LB="$R/llama-kit/build-kit-cold"

echo "== носители: что реально на диске =="
for f in "$SB/strata-q36.exe" "$SB/strata.exe" "$LB/bin/llama-server.exe" "$LB/bin/ggml-cuda.dll"; do
  if [ -f "$f" ]; then
    stat -c '  %TY-%Tm-%Td %TH:%TM %10s %n' "$f"
  else
    echo "  НЕТ: $f"
  fi
done

echo
echo "== упаковка =="
pwsh -NoProfile -File "$R/harness/scripts/pack_kit.ps1" \
  -StrataBuild "$SB" -LlamaBuild "$LB" -Version "2026-11-12b" 2>&1 | tee "$OUTLOG/pack-kit-2026-11-12b.log"
rc=${PIPESTATUS[0]}
echo "pack rc=$rc  лог: $OUTLOG/pack-kit-2026-11-12b.log"

echo
echo "== меры после упаковки =="
python -X utf8 - "$R/dist/gpu-infer-kit-measures/kit-weight.json" "$R/dist/gpu-infer-kit/elf-proof.json" <<'PY'
import json,sys
for p in sys.argv[1:]:
    try:
        d=json.load(open(p,encoding='utf-8-sig'))
    except Exception as e:
        print(f"  {p}: НЕ ПРОЧИТАНО {e}"); continue
    print(f"-- {p}")
    if "tree_mib" in d:
        print(f"   вес: файлов {d.get('files')}, дерево {d.get('tree_mib')} МиБ, zip {d.get('zip_mib')} МиБ, CUDA-рантайм {d.get('cuda_runtime_bytes')} Б, гейт {d.get('gate')}")
    if "binaries" in d and "want_archs" in d:
        print(f"   elf-proof: want {d.get('want_archs')}, cuobjdump {d.get('cuobjdump')}")
        for b in d["binaries"]:
            print(f"     {b.get('label')}: {b.get('bytes')} Б, cubin {b.get('cubin_archs')}, доказано {b.get('proven_by')}")
PY

echo
echo "== zip =="
ls -l --time-style=long-iso "$R/dist/"*.zip 2>/dev/null | tail -6
exit $rc
