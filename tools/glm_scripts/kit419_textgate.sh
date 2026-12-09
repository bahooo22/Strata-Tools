#!/usr/bin/env bash
# Приёмка -TextGate: selftest упаковщика, живой прогейт по настоящему дереву исходников и
# саботаж (подсаженный путь в копии дерева). Вердикт печатает rc каждой меры отдельно.
set -u
ENGINE="${1:-C:/Projects/Strata-3060Ti/engine}"
PACK="$ENGINE/packaging/kit/ci/pack_kit.ps1"
SRC="$ENGINE/packaging/kit"

command -v pwsh >/dev/null || { echo "ОТКАЗ: нет pwsh - проверка не состоялась"; exit 2; }

echo "=== 1. selftest упаковщика"
pwsh -NoProfile -NonInteractive -File "$PACK" -SelfTest
rc_self=$?
echo "rc(pack_kit -SelfTest)=$rc_self"

echo "=== 2. текстовые входы живого дерева"
pwsh -NoProfile -NonInteractive -File "$PACK" -TextGate -KitSrc "$SRC"
rc_live=$?
echo "rc(pack_kit -TextGate, живое дерево)=$rc_live"

echo "=== 3. саботаж: путь стенда в README копии дерева"
SAB="$(mktemp -d)"
cp "$SRC"/*.py "$SRC"/*.json "$SRC"/*.ps1 "$SRC"/START.bat "$SRC"/README.ru.md "$SRC"/README.en.md "$SAB/" 2>/dev/null
printf 'logs live in C:\\tmp\\sabotage\n' >> "$SAB/README.ru.md"
sab_out="$(pwsh -NoProfile -NonInteractive -File "$PACK" -TextGate -KitSrc "$SAB" 2>&1)"
rc_sab=$?
echo "$sab_out"
case $'\n'"$sab_out"$'\n' in
  *"$SAB"*) echo "САБОТАЖ ПОТЕРЯН: находка названа абсолютным путём копии, а не относительным именем" ;;
esac
grep -q 'sabotage' <<<"$sab_out" || { echo "САБОТАЖ НЕ НАЙДЕН: подсаженная строка не окрашена"; rc_sab=99; }
echo "rc(pack_kit -TextGate, саботаж)=$rc_sab"

echo "=== 4. отказ по входу: каталог не существует"
pwsh -NoProfile -NonInteractive -File "$PACK" -TextGate -KitSrc "C:/_no-such-kit-src"
rc_none=$?
echo "rc(pack_kit -TextGate, нет каталога)=$rc_none"

rm -rf "$SAB"
echo ""
echo "ожидалось: selftest rc=0, саботаж rc=1 и называет README.ru.md, нет каталога rc=2"
echo "факт:      selftest=$rc_self живое=$rc_live саботаж=$rc_sab нет-каталога=$rc_none"
