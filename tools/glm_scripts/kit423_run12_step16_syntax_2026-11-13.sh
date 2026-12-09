#!/bin/bash
# Каком дереве живёт прогон 12 и есть ли в его kit-release.yml `fi` вместо `}` в шаге 16.
# Если в его head_sha defect ещё на месте - прогон 12 обречён упасть на том же шаге,
# и это надо знать сейчас, а не через два часа.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
REPO="C:/Projects/Strata-3060Ti/engine"
YML=".github/workflows/kit-release.yml"
RUN=${1:-43444961732}

SHA=$(python -X utf8 -c "
import json,urllib.request,sys
r=urllib.request.Request('https://api.github.com/repos/bahooo22/Strata/actions/runs/$RUN',
                         headers={'User-Agent':'kit423','Accept':'application/vnd.github+json'})
d=json.load(urllib.request.urlopen(r,timeout=60))
print(d['head_sha'], d['status'], d.get('conclusion'), d['head_branch'])
")
rc_sha=$?
if [ $rc_sha -ne 0 ] || [ -z "$SHA" ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: прогон $RUN не прочитан (rc=$rc_sha)"
  exit 2
fi
echo "прогон $RUN: head_sha branch|статус = $SHA"
SHA12=$(echo "$SHA" | cut -d' ' -f1)

if ! git -C "$REPO" cat-file -e "$SHA12:$YML" 2>/dev/null; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: коммит $SHA12 нет в локальном дереве - нужен fetch"
  exit 2
fi
git -C "$REPO" show "$SHA12:$YML" > E:/tmp/kit423_yml_run12.yml
echo "yml прогона 12: $(wc -c < E:/tmp/kit423_yml_run12.yml) байт (HEAD: $(wc -c < "$REPO/$YML"))"

echo "=== закрывающая строка ветки if в шаге 16 (прогон 12) ==="
grep -n -A2 -B1 "релиз \$KIT_TAG недоступен gh" E:/tmp/kit423_yml_run12.yml
echo "=== то же в HEAD ==="
grep -n -A2 -B1 "релиз \$KIT_TAG недоступен gh" "$REPO/$YML"

echo "=== diff прогон 12 -> HEAD ==="
diff -u E:/tmp/kit423_yml_run12.yml "$REPO/$YML" | head -n 20
echo "ИТОГ: сравнение выполнено"
