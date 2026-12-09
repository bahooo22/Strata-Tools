#!/usr/bin/env bash
# kit485: гейты перед коммитом правки про README-пару внутри архива.
# Меряет: состав правок, переносимость текстов комплекта (-TextGate), пригодность починенной
# меры (py_compile + leakcheck) и её живой прогон на новом тексте. Коды: 0 - все гейты зелёные,
# 1 - гейт красный, 2 - проверка не состоялась.
set -u
REPO=C:/Projects/Strata-3060Ti/engine
MEASURE=E:/tmp/kit_release_asset_gate_2026-11-13.py
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
cd "$REPO" || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет дерева $REPO"; exit 2; }

echo "=== изменённые пути (вне индекса) ==="
git status --porcelain
echo "=== numstat ==="
git diff --numstat -- packaging/kit/README.ru.md packaging/kit/README.en.md
n=$(git status --porcelain | grep -vc '^[MARCUD]  ' || true)
if [ "$n" != "2" ]; then
  echo "ВЕРДИКТ: изменённых путей $n, ждали 2 (README-пара)"
  exit 1
fi

pwsh -NoProfile -File "$REPO/packaging/kit/ci/pack_kit.ps1" -TextGate -KitSrc "$REPO/packaging/kit" > E:/tmp/kit485_textgate.txt 2>&1
rc_tg=$?
echo "TextGate: rc=$rc_tg"
tail -3 E:/tmp/kit485_textgate.txt
if [ "$rc_tg" != "0" ]; then
  echo "ВЕРДИКТ: гейт переносимости текстов красный"
  exit 1
fi

python -m py_compile "$MEASURE" 2> E:/tmp/kit485_compile.txt
rc_py=$?
echo "py_compile меры: rc=$rc_py байт=$(wc -c < "$MEASURE") строк=$(wc -l < "$MEASURE")"
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$LEAK" --prose "$MEASURE" > E:/tmp/kit485_leak.txt 2>&1
rc_leak=$?
echo "leakcheck меры: rc=$rc_leak $(tail -1 E:/tmp/kit485_leak.txt)"

PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$MEASURE" kit-2026-11-13 > E:/tmp/kit485_gate.txt 2>&1
rc_gate=$?
echo "живая приёмка ассета после правки меры: rc=$rc_gate"
grep -E "тег|README.ru.md =|README.en.md =|прогон-подтверждение|ИТОГ" E:/tmp/kit485_gate.txt

if [ "$rc_py" != "0" ] || [ "$rc_leak" != "0" ] || [ "$rc_gate" != "0" ]; then
  echo "ВЕРДИКТ: один из гейтов не зелёный (py=$rc_py leak=$rc_leak gate=$rc_gate)"
  exit 1
fi
echo "ВЕРДИКТ: все гейты зелёные"
exit 0
