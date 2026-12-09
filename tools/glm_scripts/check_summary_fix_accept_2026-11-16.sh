#!/usr/bin/env bash
# Приёмка правок мерок: скан утечек канонической меркой по изменённым файлам + определение,
# в каком git-дереве живёт glm/scripts (коммитить надо там, где корень).
# Файлы можно передать аргументами; без аргументов - список правок этого вечера.
set -u
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

FILES=("$@")
if [ ${#FILES[@]} -eq 0 ]; then
  FILES=("$S/grid16_run_2026-11-16.py" "$S/grid16_summary_2026-11-16.py" \
         "$S/dirty_since_1400_2026-11-16.py" "$S/apply_best_2026-11-16.py" \
         "$S/best_provenance_2026-11-16.py" "$S/engine_compare_2026-11-16.py" \
         "$S/verify_offline_carriers_2026-11-16.sh")
fi

echo "== leakcheck по изменённым файлам (0 чисто, 1 находки, 2 проверка не состоялась) =="
rc_findings=0
rc_noscope=0
for f in "${FILES[@]}"; do
  python -X utf8 "$LEAK" --prose "$f"
  rc=$?
  bytes=$(wc -c < "$f" 2>/dev/null || echo 0)
  lines=$(wc -l < "$f" 2>/dev/null || echo 0)
  echo "  rc=$rc байт=$bytes строк=$lines  $f"
  [ "$rc" -eq 1 ] && rc_findings=$((rc_findings + 1))
  # rc=2 - не «чисто», а пустой или нечитаемый вход: опечатка в имени съедает проверку молча.
  [ "$rc" -eq 2 ] && rc_noscope=$((rc_noscope + 1))
  [ "$bytes" -eq 0 ] && rc_noscope=$((rc_noscope + 1))
done

echo ""
echo "== git-дерево =="
for d in "E:/eXample/Documents/Source/Github/_work_with_llm" "E:/eXample/Documents/Source/Github"; do
  top=$(git -C "$d" rev-parse --show-toplevel 2>&1)
  echo "  $d -> $top"
done
git -C "E:/eXample/Documents/Source/Github/_work_with_llm" status --short -- glm/scripts 2>&1 | head -20

echo ""
echo "проверено файлов: ${#FILES[@]}; с находками: $rc_findings; где проверка не состоялась: $rc_noscope"
[ "$rc_noscope" -ne 0 ] && echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ по $rc_noscope файлам(у)" && exit 2
[ "$rc_findings" -ne 0 ] && echo "НАХОДКИ в $rc_findings файл(ах)" && exit 1
echo "Чисто"
