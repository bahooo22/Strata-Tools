#!/usr/bin/env bash
# Инвентарь носителей strata-q36.exe / ggml-cuda.dll на стенде + к какому дереву/коммиту они относятся.
# Только чтение. Сырое: E:/tmp/engine-carriers-2026-11-12.txt
set -u
OUT=/e/tmp/engine-carriers-2026-11-12.txt
: > "$OUT"

echo "== каталоги верхнего уровня стенда =="
ls -d /c/Projects/Strata-3060Ti/*/ 2>/dev/null | sed 's|/c/Projects/Strata-3060Ti/||' | tee -a "$OUT"

echo ""
echo "== все strata-q36.exe: байт, sha256(12),mtime, путь =="
find /c/Projects/Strata-3060Ti -maxdepth 4 -name 'strata-q36.exe' -printf '%10s  %TY-%Tm-%Td %TH:%TM  %p\n' 2>/dev/null | sort -k3 | tee -a "$OUT"

echo ""
echo "== sha256 каждого exe (первые 12) =="
find /c/Projects/Strata-3060Ti -maxdepth 4 -name 'strata-q36.exe' 2>/dev/null | while read -r f; do
  s=$(sha256sum "$f" | cut -c1-12)
  printf '  %s  %s\n' "$s" "${f#/c/Projects/Strata-3060Ti/}"
done | tee -a "$OUT"

echo ""
echo "== ветки/коммиты git-деревьев, из которых собрали =="
for d in engine engine-kit-kitall engine-b2 engine-fa engine-q4kd engine-stock engine-gdn harness llama-kit llama.cpp; do
  if [ -d "/c/Projects/Strata-3060Ti/$d/.git" ]; then
    printf '  %-20s %s  %s\n' "$d" \
      "$(git -C "/c/Projects/Strata-3060Ti/$d" rev-parse --abbrev-ref HEAD)" \
      "$(git -C "/c/Projects/Strata-3060Ti/$d" log -1 --format='%h %ad %s' --date=short | cut -c1-80)"
  else
    printf '  %-20s (нет .git)\n' "$d"
  fi
done | tee -a "$OUT"

echo ""
echo "== живые ли каталоги сборки, на которые ссылаются мёртвые профили =="
for p in engine-kit-kitall/build-kit engine/build-q3 engine-q4kd/build engine-fa/build-fa \
         engine-stock/build-stock engine/build-a engine/build-mtp-last engine/build-c-only \
         engine/build-kit engine/build engine-b2/build-b2 engine-gdn/build-gdn \
         llama-kit/build-kit-cold llama-kit/build-kit-all; do
  if [ -d "/c/Projects/Strata-3060Ti/$p" ]; then
    n=$(find "/c/Projects/Strata-3060Ti/$p" -maxdepth 1 -type f | wc -l)
    printf '  ЕСТЬ   %-32s файлов в корне %s\n' "$p" "$n"
  else
    printf '  НЕТ    %-32s\n' "$p"
  fi
done | tee -a "$OUT"

echo ""
echo "== тот же список по старому пути E: (junction?) =="
for p in engine/build-q3 engine/build engine; do
  if [ -e "/e/eXample/Documents/Source/Github/Strata-3060Ti/$p" ]; then
    printf '  ЕСТЬ   E:/.../Strata-3060Ti/%s\n' "$p"
  else
    printf '  НЕТ    E:/.../Strata-3060Ti/%s\n' "$p"
  fi
done | tee -a "$OUT"
ls -l /e/eXample/Documents/Source/Github/ 2>/dev/null | grep -i strata | tee -a "$OUT"

echo ""
echo "== конфиги: какая доля strata-профилей ссылается на C: против E: =="
cd /c/Projects/Strata-3060Ti/harness/config || exit 1
printf '  exe на C:      %s\n' "$(grep -l -F 'C:\\\\Projects\\\\Strata-3060Ti' *.json 2>/dev/null | wc -l)"
printf '  exe на E:      %s\n' "$(grep -l -F 'E:\\\\eXample' *.json 2>/dev/null | wc -l)"
printf '  всего json     %s\n' "$(ls *.json | wc -l)"

echo ""
echo "== llama-профили (для сверки путей ggml-cuda.dll) =="
ls *.json | grep -c -i llama
for f in $(ls | grep -i llama | head -6); do
  printf '  %s -> %s\n' "$f" "$(python -X utf8 -c "import json,sys;print(json.load(open(sys.argv[1],encoding='utf-8')).get('exe'))" "$f" 2>/dev/null)"
done

echo ""
echo "digest: $OUT байт $(wc -c < "$OUT")"
