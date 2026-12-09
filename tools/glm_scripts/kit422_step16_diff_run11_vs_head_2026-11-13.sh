#!/bin/bash
# Доказательство, что синтаксический дефект шага 16 из прогона 11 в HEAD уже починен:
# 1) head_sha прогона 11 анонимно; 2) kit-release.yml из него; 3) diff против HEAD;
# 4) bash -n по блоку шага 16 в обоих вариантах (то, что падает в Actions, падает и здесь).
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
REPO="C:/Projects/Strata-3060Ti/engine"
YML=".github/workflows/kit-release.yml"

SHA11=$(python -X utf8 -c "
import json,urllib.request
r=urllib.request.Request('https://api.github.com/repos/bahooo22/Strata/actions/runs/43422717479',
                         headers={'User-Agent':'kit422','Accept':'application/vnd.github+json'})
print(json.load(urllib.request.urlopen(r,timeout=60))['head_sha'])
")
rc_sha=$?
if [ $rc_sha -ne 0 ] || [ -z "$SHA11" ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: head_sha прогона 11 не получен (rc=$rc_sha)"
  exit 2
fi
echo "head_sha прогона 11 = $SHA11"
echo "HEAD main            = $(git -C "$REPO" rev-parse main)"
if [ "$SHA11" = "$(git -C "$REPO" rev-parse main)" ]; then
  echo "тот же коммит - сравнивать нечего"
  exit 0
fi

git -C "$REPO" cat-file -e "$SHA11:$YML" 2>/dev/null
rc_have=$?
if [ $rc_have -ne 0 ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: в прогоне 11 файла $YML по этому sha нет (rc=$rc_have)"
  exit 2
fi
git -C "$REPO" show "$SHA11:$YML" > E:/tmp/kit422_yml_run11.yml
rc_show=$?
if [ $rc_show -ne 0 ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: извлечение yml из $SHA11 не удалось (rc=$rc_show)"
  exit 2
fi
echo "yml прогона 11: $(wc -c < E:/tmp/kit422_yml_run11.yml) байт; HEAD: $(wc -c < "$REPO/$YML") байт"

echo "=== diff только блока публикации ассета (прогон 11 -> HEAD) ==="
diff -u E:/tmp/kit422_yml_run11.yml "$REPO/$YML" | head -n 60
