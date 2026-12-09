#!/usr/bin/env bash
# Сверка результата упаковки + карта профилей, ведущих на несуществующие build-деревья.
set -u
R="C:/Projects/Strata-3060Ti"

echo "== A. что в рабочем комплекте dist/gpu-infer-kit =="
if [ -d "$R/dist/gpu-infer-kit" ]; then
  echo "  файлов всего: $(find "$R/dist/gpu-infer-kit" -type f | wc -l)"
  find "$R/dist/gpu-infer-kit/bin" -maxdepth 1 -type f -printf '  %TY-%Tm-%Td %TH:%TM %10s %f\n' 2>/dev/null | sort -k4
else
  echo "  НЕТ каталога"
fi
echo "-- стадия, из которой собран zip"
find "$R/dist/stage/gpu-infer-kit/bin" -maxdepth 1 -type f -printf '  %TY-%Tm-%Td %TH:%TM %10s %f\n' 2>/dev/null | sort -k4

echo
echo "== B. лист zip 2026-11-12b (имена + версии dll) =="
python -X utf8 - "$R/dist/gpu-infer-kit-2026-11-12b.zip" <<'PY'
import sys, zipfile
z = zipfile.ZipFile(sys.argv[1])
names = z.namelist()
print(f"  записей: {len(names)}")
for n in sorted(names):
    i = z.getinfo(n)
    print(f"  {i.file_size:12d}  {n}")
PY

echo
echo "== C. профили харнеса: какие ведут куда =="
for f in "$R"/harness/config/*.json; do
  python -X utf8 -c '
import json,sys,os,re
p=sys.argv[1]
try: d=json.load(open(p,encoding="utf-8-sig"))
except Exception as e:
    print(f"  {os.path.basename(p)}: НЕ ПРОЧИТАНО {e}"); raise SystemExit
s=json.dumps(d)
paths=sorted(set(re.findall(r"[A-Za-z]:[\\\\/][^\"]*?\.(?:exe|dll|gguf)", s)))
for q in paths:
    real=q.replace("\\\\","\\").replace("\\","/")
    mark="есть" if os.path.exists(real) else "НЕТ"
    if mark=="НЕТ" or "kitall" in q or "build-kit" in q:
        print(f"  {os.path.basename(p)}: [{mark}] {q}")
' "$f"
done
echo "-- уникальные отсутствующие носители среди всех профилей"
grep -rhoaE '"[A-Za-z]:[^"]*strata[^"]*\.exe"' "$R"/harness/config/*.json 2>/dev/null | sort -u
