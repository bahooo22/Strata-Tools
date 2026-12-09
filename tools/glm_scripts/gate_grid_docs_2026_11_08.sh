#!/usr/bin/env bash
# Гейт пары grid-2026-11-08 (RU+EN) после точечных правок 4.2/4.3/4.4/6.
# 1) leakcheck по обоим файлам (печать размера входа, rc сразу после меры);
# 2) build_manifest --check;
# 3) git status по docs.
set -u
REPO="C:/Projects/Strata-3060Ti"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
DOCS=("docs/measurements/grid-2026-11-08.md" "docs/measurements/grid-2026-11-08.en.md")
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

cd "$REPO" || exit 1

for f in "${DOCS[@]}"; do
  echo "== leakcheck $f"
  wc -c < "$f"
  python -X utf8 "$LEAK" --prose "$f"
  rc=$?
  echo "rc_leak=$rc"
  [ $rc -ne 0 ] && exit $rc
done

echo "== build_manifest --check"
python -X utf8 docs/build_manifest.py --check
rc=$?
echo "rc_manifest=$rc"

echo "== git status docs"
git status --short -- docs harness | head -20
exit $rc
