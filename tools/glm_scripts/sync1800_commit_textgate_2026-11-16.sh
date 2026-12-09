#!/bin/bash
# Ритуал приёмки тела коммита sync1760: numstat, затем leakcheck последним вызовом.
BODY='C:/Projects/Strata-3060Ti/engine/.git/MSG_sync1760_textgate_waiver'
cd 'C:/Projects/Strata-3060Ti/engine' || exit 2
echo '=== git status --short ==='
git status --short
echo '=== numstat этого коммита (ждём 0 2 packaging/kit/ci/pack_kit.ps1) ==='
git diff --numstat -- packaging/kit/ci/pack_kit.ps1
echo '=== размер тела ==='
wc -c "$BODY"
echo '=== leakcheck --prose (последний вызов перед git commit -F) ==='
python -X utf8 'E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py' --prose "$BODY"
rc=$?
echo "leakcheck rc=$rc"
exit $rc
