#!/usr/bin/env bash
# Скан утечек по всем поверхностям двузначного вердикта super-chunk N=8: 24 копии отчётов
# (три семейства в четырёх локациях, по два языка), оба первичника сетки 11.11, реестр
# отвергнутых рычагов и сами меры. Производные копии наследуют текст эталона, поэтому
# «чисто в эталоне» не доказывает чистоты копии в форке.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
S="$(cd "$(dirname "$0")" && pwd)"
SESS="$S/../2026-11-11_session"
L='E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py'
P='C:/Projects/Strata-3060Ti'

FILES=()
for pair in "full-measurement-report" "llama-fork-report" "strata-fork-report"; do
  for lang in "" ".ru"; do
    for dir in "docs/reports" "engine/docs/research" "engine-kit-kitall/docs/research" "llama.cpp/bench-3060ti"; do
      name="$pair$lang.md"
      [ "$dir" = "docs/reports" ] && name="2026-11-11-$name"
      FILES+=("$P/$dir/$name")
    done
  done
done
FILES+=("$P/docs/measurements/grid-2026-11-11.md" "$P/docs/measurements/grid-2026-11-11.en.md")
FILES+=("$SESS/rejects.json" "$S/rejects_row_apply_2026-11-11.py" "$S/super_chunk_prose_apply_2026-11-11.py")
FILES+=("$S/kitall_stamp_2026-11-11.py" "$S/coder_grid_log_stamps_2026-11-11.py" "$S/coder_grid_finish_2026-11-11.py")

echo "файлов на входе: ${#FILES[@]}"
total=0
for f in "${FILES[@]}"; do
  if [ ! -f "$f" ]; then echo "НЕТ ФАЙЛА  $f"; exit 2; fi
  n=$(wc -c < "$f"); total=$((total + n)); echo "$n  $f"
done
echo "суммарный размер входа: $total Б"
if [ "$total" -eq 0 ]; then echo "ПРОВАЛ МЕРЫ: пустой вход"; exit 2; fi

python -X utf8 "$L" --prose "${FILES[@]}" > "$SESS/super-chunk-prose-leakcheck.txt" 2>&1
rc=$?
tail -25 "$SESS/super-chunk-prose-leakcheck.txt"
echo "leakcheck rc=$rc (0 чисто, 1 находки, 2 проверка не состоялась)"
exit $rc
