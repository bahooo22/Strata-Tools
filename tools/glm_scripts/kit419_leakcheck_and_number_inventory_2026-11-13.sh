#!/bin/bash
# 1) leakcheck по перенесённым мерам; 2) инвентарь мест, где стоят числа прогона 11
#    (852 112 426 и 43422717479) — полный список файлов, которые придётся править в #358.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
STORE="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"

cp -n "E:/tmp/kit418_copy_measures_to_store_2026-11-13.sh" "$STORE/" 2>/dev/null || true

FILES=""
for f in kit412_doc_gates_2026-11-13.sh kit413_body_acceptance_2026-11-13.sh \
         kit414_llama_doc_gates_2026-11-13.sh kit415_llama_body_acceptance_2026-11-13.sh \
         kit416_llama_push_runs_2026-11-13.py kit417_release_body_source_2026-11-13.py \
         kit418_copy_measures_to_store_2026-11-13.sh; do
  [ -f "$STORE/$f" ] || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет $STORE/$f"; exit 2; }
  FILES="$FILES $STORE/$f"
done

echo "=== leakcheck по 7 мерам сегмента ==="
python -X utf8 "$LEAK" --prose $FILES
rc_leak=$?
echo "rc_leak=$rc_leak"

echo
echo "=== инвентарь упоминаний веса и прогона 11 в рабочих деревьях ==="
for repo in "C:/Projects/Strata-3060Ti/engine" "C:/Projects/Strata-3060Ti/llama.cpp"; do
  if [ ! -d "$repo" ]; then
    echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет дерева $repo"
    exit 2
  fi
  for needle in "852 112 426" "852112426" "43422717479"; do
    n=$(git -C "$repo" grep -l -F "$needle" -- '*.md' 2>/dev/null | wc -l)
    echo "$(basename "$repo") | \"$needle\" | файлов .md = $n"
    git -C "$repo" grep -l -F "$needle" -- '*.md' 2>/dev/null | sed 's/^/    /'
  done
done

if [ "$rc_leak" -eq 2 ]; then
  echo "ИТОГ: ПРОВЕРКА НЕ СОСТОЯЛАСЬ (rc=2)"
  exit 2
fi
echo "ИТОГ: leakcheck rc=$rc_leak"
