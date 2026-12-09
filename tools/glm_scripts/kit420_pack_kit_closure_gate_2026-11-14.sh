#!/bin/bash
# Приёмка гейта состава комплекта после правки П.3 (задача #361): самоконтроль носителя
# AST-замыкания и самотест упаковщика, живое замыкание по дереву движка, затем leakcheck-канон
# по двум изменённым файлам. Печатает rc сразу после каждой меры и итог ok/bad.
# Коды: 0 - всё зелёное, 1 - хотя бы одна мера упала, 2 - прогон не состоялся.
set -u
CI=/c/Projects/Strata-3060Ti/engine/packaging/kit/ci
REPO=/c/Projects/Strata-3060Ti/engine
SCAN=/e/eXample/Documents/Source/Github/leakcheck/leakcheck.py
cd "$CI" || exit 2
command -v pwsh >/dev/null 2>&1 || { echo "ОТКАЗ: нет pwsh - самоконтроли не запустить"; exit 2; }
[ -f "$SCAN" ] || { echo "ОТКАЗ: нет leakcheck-канона $SCAN - прогон не состоялся"; exit 2; }
PY="${PYTHON:-python}"
command -v "$PY" >/dev/null 2>&1 || { echo "ОТКАЗ: нет python ($PY) - прогон не состоялся"; exit 2; }

ok=0; bad=0
run() {
    local label="$1"; shift
    local out="/e/tmp/kit420-$(echo "$label" | tr ' ' '-').txt"
    "$@" >"$out" 2>&1
    local rc=$?
    if [ $rc -eq 0 ]; then ok=$((ok + 1)); printf '  ok   %-34s rc=0\n' "$label"
    else bad=$((bad + 1)); printf '  FAIL %-34s rc=%s\n' "$label" $rc; fi
    echo "       выход: $out ($(wc -l <"$out") строк)"
    tail -3 "$out" | sed 's/^/       /'
}

run "web_closure --selftest"  "$PY" -X utf8 ./web_closure.py --selftest
run "web_closure живое дерево" "$PY" -X utf8 ./web_closure.py --repo "$REPO"
run "pack_kit -SelfTest"      pwsh -NoProfile -File ./pack_kit.ps1 -SelfTest

echo
echo "=== leakcheck по изменённым файлам ==="
"$PY" -X utf8 "$SCAN" ./web_closure.py ./pack_kit.ps1
scan=$?
echo "rc(scan)=$scan"
[ $scan -eq 2 ] && { echo "ИТОГ: скан не состоялся (rc=2)"; exit 2; }
[ $scan -eq 0 ] && ok=$((ok + 1)) || bad=$((bad + 1))
echo
echo "kit420: ok=$ok bad=$bad"
[ $bad -eq 0 ] || { echo "ИТОГ: есть падения"; exit 1; }
echo "GATE OK"
exit 0
