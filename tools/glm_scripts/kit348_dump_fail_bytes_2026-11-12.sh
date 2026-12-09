#!/usr/bin/env bash
# Съёмка красного контроля «прежняя холодная сборка найдена» в настоящем selftest:
# печатаем строку FAIL как есть и её байты, чтобы отличить «значения равны, но сравнение
# лжет» от «в одном из значений невидимый символ».
set -u
cd /c/Projects/Strata-3060Ti/engine || exit 3
out=$(mktemp)
pwsh -NoProfile -NonInteractive -ExecutionPolicy Bypass -File packaging/kit/ci/build_kit.ps1 -SelfTest > "$out" 2>&1
rc=$?
echo "rc(build_kit.ps1 -SelfTest)=$rc"
echo "--- последние строки ---"
tail -n 6 "$out"
echo "--- все FAIL ---"
grep -n '^FAIL' "$out"
echo "--- байты строки FAIL про прежнюю холодную ---"
grep 'прежняя холодная' "$out" | od -An -c | tr -s ' '
cp "$out" /c/tmp/selftest348.log
echo "лог сохранён: $out"
