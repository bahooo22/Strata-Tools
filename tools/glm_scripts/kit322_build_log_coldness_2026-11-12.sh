#!/usr/bin/env bash
# Мера: сколько компиляций/линковок в каждом снятом build-strata.log и what build-measure.json
# про них утверждает. Нужно, чтобы отличить ХОЛОДУЮ сборку (как в Actions) от частичной:
# README обосновывает лимит 180 минут числами из build-measure.json.
set -u
BASE="/c/Projects/Strata-3060Ti/dist"
for d in gpu-infer-kit-measures gpu-infer-kit-strata-cold gpu-infer-kit-strata-cold2 gpu-infer-kit-strata-cold3 _superseded/gpu-infer-kit-2026-11-12-nightly; do
  log="$BASE/$d/build-strata.log"
  if [ ! -f "$log" ]; then echo "$d: НЕТ ЛОГА"; continue; fi
  bytes=$(stat -c %s "$log")
  cxx=$(grep -c "Building CXX object" "$log")
  cu=$(grep -c "Building CUDA object" "$log")
  link=$(grep -c "Linking .* object" "$log")
  prog=$(grep -oE "\[[ ]*[0-9]+/[ ]*[0-9]+\]" "$log" | tail -1)
  echo "$d: ${bytes} Б  CXX=${cxx} CUDA=${cu} link=${link} последняя метка ninja=${prog}"
done
echo
echo "=== что утверждает активная мера ==="
python -X utf8 -c "
import json
d=json.load(open(r'C:\Projects\Strata-3060Ti\dist\gpu-infer-kit\build-measure.json',encoding='utf-8'))
for n,e in d['engines'].items():
    print(n, 'build_s=',e['build_s'],'compiles=',e['build_compiles'],'links=',e['build_links'],
          'log_bytes=',e['build_log_bytes'],'kind=',e['build_kind'],'build_dir=',e['build_dir'])
"
