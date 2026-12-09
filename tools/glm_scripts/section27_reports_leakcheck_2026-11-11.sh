#!/usr/bin/env bash
# Скан утечек по поверхностям пересборки отчётов: черновики, шесть копий сводного отчёта,
# раскладчик копий и оба тела коммитов этапа. Производные документы наследуют текст черновика,
# поэтому «чисто в черновике» не доказывает чистоту копии в форке.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
S="$(cd "$(dirname "$0")" && pwd)"
SESS="$S/../2026-11-11_session"
L='E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py'
P='C:/Projects/Strata-3060Ti'

FILES=(
  "$SESS/report-full-draft-ru.md" "$SESS/report-full-draft-en.md"
  "$S/publish_fork_copies_2026-11-11.py" "$S/publish_reports_2026-11-11.py"
  "$P/docs/reports/2026-11-11-full-measurement-report.md"
  "$P/docs/reports/2026-11-11-full-measurement-report.ru.md"
  "$P/engine/docs/research/full-measurement-report.md"
  "$P/engine/docs/research/full-measurement-report.ru.md"
  "$P/llama.cpp/bench-3060ti/full-measurement-report.md"
  "$P/llama.cpp/bench-3060ti/full-measurement-report.ru.md"
)
echo "файлов на входе: ${#FILES[@]}"
total=0
for f in "${FILES[@]}"; do
  if [ ! -f "$f" ]; then echo "НЕТ ФАЙЛА  $f"; exit 2; fi
  n=$(wc -c < "$f"); total=$((total + n)); echo "$n  $f"
done
echo "суммарный размер входа: $total Б"
if [ "$total" -eq 0 ]; then echo "ПРОВАЛ МЕРЫ: пустой вход"; exit 2; fi

python -X utf8 "$L" --prose "${FILES[@]}" > "$SESS/section27-reports-leakcheck.txt" 2>&1
rc=$?
tail -20 "$SESS/section27-reports-leakcheck.txt"
echo "leakcheck rc=$rc (0 чисто, 1 находки, 2 проверка не состоялась)"
exit $rc