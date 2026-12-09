#!/bin/bash
# Сверка диффов после текстовых правок #358 (numstat из git, ни одной цифры на глаз) + повторный
# текстовый гейт на дереве + снимок прогона 12. Ничего не коммитит.
set -u
ENGINE="C:/Projects/Strata-3060Ti/engine"
KIT_SRC="$ENGINE/packaging/kit"

echo "== numstat правок (engine) =="
git -C "$ENGINE" diff --numstat -- packaging/README.md packaging/kit/README.ru.md packaging/kit/README.en.md
echo
echo "== сами диффы =="
git -C "$ENGINE" diff -- packaging/README.md packaging/kit/README.ru.md packaging/kit/README.en.md

echo
echo "== текстовый гейт на дереве после правок =="
pwsh -NoProfile -NonInteractive -File "$KIT_SRC/ci/pack_kit.ps1" -TextGate -KitSrc "$KIT_SRC" \
  > "E:/tmp/out_kit443_textgate_after.txt" 2>&1
rc_text=$?
echo "rc(pack_kit -TextGate)=$rc_text"
cat "E:/tmp/out_kit443_textgate_after.txt"

echo
echo "== прогон 12 =="
python -X utf8 "E:/tmp/kit406_run_steps_2026-11-13.py" 43444961732 > "E:/tmp/out_kit443_run12.txt" 2>&1
rc_run=$?
echo "rc(kit406)=$rc_run"
tail -n 12 "E:/tmp/out_kit443_run12.txt"
echo "ИТОГ: rc_text=$rc_text rc_run=$rc_run"
