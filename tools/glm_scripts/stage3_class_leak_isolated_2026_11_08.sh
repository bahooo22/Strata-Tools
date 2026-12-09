#!/bin/bash
# Изолированный leakcheck по двум документам, изменённым этим ходом (без manifest.js,
# где три прежние находки зеркалят заголовки чужого китайского README и запись botgate 09.2026).
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
python -X utf8 "E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py" --prose \
  "C:/Projects/Strata-3060Ti/docs/measurements/grid-2026-11-08.md" \
  "C:/Projects/Strata-3060Ti/docs/measurements/grid-2026-11-08.en.md"
echo "leakcheck rc=$?"
echo
echo "===== справочно: отдельно manifest.js (какие именно строки дают находки) ====="
python -X utf8 "E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py" --prose \
  "C:/Projects/Strata-3060Ti/docs/manifest.js" 2>&1 | grep -oE 'manifest\.js:[0-9]+|ЕСТЬ НАХОДОК: [0-9]+|Чисто'
