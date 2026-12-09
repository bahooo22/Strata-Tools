#!/usr/bin/env bash
# Предпросмотр записи: ни одного файла на диске, только план «был бы записан».
# Вызов: bash adopt_dryrun_2026-11-11.sh МЕТКА [ЛИМИТ]
set -u
LABEL="${1:-dry}"
LIMIT="${2:-10}"
DOCS="C:/Projects/Strata-3060Ti/docs"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
cd "$DOCS" || exit 3
python -X utf8 -m py_compile inbox_autopilot.py
rc=$?
echo "compile rc=$rc"
[ $rc -ne 0 ] && exit $rc
python -X utf8 inbox_autopilot.py --dry-run --limit "$LIMIT" > "$OUT/dryrun-$LABEL-$LIMIT.log" 2>&1
rc=$?
echo "dry-run rc=$rc -> dryrun-$LABEL-$LIMIT.log"
tail -6 "$OUT/dryrun-$LABEL-$LIMIT.log"
ls "$DOCS/imported" 2>/dev/null | wc -l
exit $rc
