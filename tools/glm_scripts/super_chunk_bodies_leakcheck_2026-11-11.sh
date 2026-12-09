#!/usr/bin/env bash
# Вычитка тел коммита двузначного вердикта единой меркой до коммита ( Шаг 4 ритуала ).
# Пути тел: engine (ветка main), worktree kit-all и llama.cpp. Код возврата снимается сразу
# после сканера, не из пайпа; rc=2 читается как «проверка не состоялась».
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
L='E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py'
P='C:/Projects/Strata-3060Ti'
B=(engine/.git/MSG_super8verdict1111
   engine/.git/worktrees/engine-kit-kitall/MSG_super8verdict1111
   llama.cpp/.git/MSG_super8verdict1111)
FILES=()
for f in "${B[@]}"; do FILES+=("$P/$f"); done
total=0
for f in "${FILES[@]}"; do
  if [ ! -f "$f" ]; then echo "НЕТ ФАЙЛА  $f"; exit 2; fi
  n=$(wc -c < "$f"); total=$((total + n)); echo "$n  $f"
done
echo "суммарный размер входа: $total Б"
[ "$total" -eq 0 ] && { echo "ПРОВАЛ МЕРЫ: пустой вход"; exit 2; }
python -X utf8 "$L" --version
python -X utf8 "$L" --prose "${FILES[@]}"
rc=$?
echo "leakcheck rc=$rc (0 чисто, 1 находки, 2 проверка не состоялась)"
[ "$rc" -eq 2 ] && { echo "ПРОВАЛ МЕРЫ: rc=2 — проверка не состоялась, не путать с чисто"; exit 2; }
exit $rc
