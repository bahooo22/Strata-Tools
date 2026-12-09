#!/usr/bin/env bash
# Подбираем по одному маркеру на каждый go-набор: берём длинные идентификаторы, которые
# ветка ДОБАВИЛА в код, и проверяем, стоит ли такой идентификатор в дереве kit-all.
# Read-only: только git diff/grep на чтение.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
E='C:/Projects/Strata-3060Ti/engine'
OUT='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/kitall-markers-2026-11-11.txt'
: > "$OUT"
for br in fa-mma q4k-down-experts q36-oom-diagnostics pr-serve-oom-mib gdn-step0 all-build-2026-11-09; do
  base=$(git -C "$E" merge-base "$br" kit-all)
  echo "########## $br (база ${base:0:8})" >> "$OUT"
  git -C "$E" diff "$base" "$br" -- '*.cu' '*.cpp' '*.hpp' '*.py' \
    | grep '^+' | grep -oE '\b[a-z_][a-z0-9_]{9,}\b' | sort | uniq -c | sort -rn \
    | head -n 10 >> "$OUT"
  echo "--- проверка первых восьми идентификаторов в дереве kit-all:" >> "$OUT"
  ids=$(git -C "$E" diff "$base" "$br" -- '*.cu' '*.cpp' '*.hpp' '*.py' \
        | grep '^+' | grep -oE '\b[a-z_][a-z0-9_]{9,}\b' | sort -u | head -n 8)
  for id in $ids; do
    n=$(git -C "$E" grep -l -I -w "$id" kit-all 2>/dev/null | wc -l)
    printf '  %-30s в kit-all файлов=%s\n' "$id" "$n" >> "$OUT"
  done
  echo >> "$OUT"
done
cat "$OUT"
