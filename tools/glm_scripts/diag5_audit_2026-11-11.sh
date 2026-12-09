#!/usr/bin/env bash
# Пятая диагностика: классы железа в detect --selftest, что именно проверяет check_kit_zip,
# и опубликованы ли числа coder-сетки, на которые ссылается harness/kit/models.json.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
P='C:/Projects/Strata-3060Ti'
KIT="$P/harness/kit"
S='E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts'
OUT='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/diag5-audit-2026-11-11.txt'
: > "$OUT"
say() { printf '%s\n' "$*" >> "$OUT"; }

say "########## A. классы подмены в detect --selftest"
grep -n "SELFTEST_FAKES = " -A 30 "$KIT/detect.py" | grep -oE '^\s*[0-9]+.?\s*\("[a-z0-9-]+"' | head -12 >> "$OUT"
say "--- что печатает selftest по классам"
python -X utf8 "$KIT/detect.py" --selftest 2>&1 | grep -iE "класс|verdict|не ниже|выше|слабая|предупрежд" | head -15 >> "$OUT"

say ""
say "########## B. src-якоря в harness/kit/models.json"
python -X utf8 -c "
import json,collections,io
d=json.load(io.open(r'$KIT/models.json',encoding='utf-8-sig'))
def walk(o):
    if isinstance(o,dict):
        for k,v in o.items():
            if k=='src': yield v
            else:
                yield from walk(v)
    elif isinstance(o,list):
        for x in o: yield from walk(x)
c=collections.Counter(walk(d))
for k,v in c.most_common(): print('%3d  %s'%(v,k))
" >> "$OUT" 2>&1

say ""
say "########## C. published numbers: есть ли 1350.0 / 1248.6 / 840.8 в docs"
for n in 1350.0 1248.6 1163.3 912.4 840.8; do
  printf '%-9s ' "$n" >> "$OUT"
  m=$(grep -rl -- "$n" "$P/docs" 2>/dev/null | head -3 | tr '\n' ' ')
  say "-> ${m:-НЕТ В DOCS}"
done

say ""
say "########## D. что проверяет check_kit_zip"
grep -n "def check\|run\|__pycache__\|namelist\|assert\|проблем" "$S/check_kit_zip_2026-11-11.py" | head -25 >> "$OUT"

say ""
say "########## E. сколько текстовых файлов в zip и есть ли среди них пути стенда"
python -X utf8 -c "
import zipfile,io,re
z=zipfile.ZipFile(r'$P/dist/gpu-infer-kit-kitall.zip')
pat=re.compile(rb'D:\\\\|F:\\\\|C:\\\\Users')
hits=[]
for n in z.namelist():
    if n.endswith('/'): continue
    b=z.read(n)
    if pat.search(b): hits.append(n)
print('записей:',len(z.namelist()),'с путями стенда:',len(hits))
print(hits[:10])
" >> "$OUT" 2>&1

cat "$OUT"
