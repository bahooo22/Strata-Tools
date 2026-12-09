#!/usr/bin/env bash
# Приёмка плана rosy-glen-linnet по фактическому состоянию (16.11).
# Только чтение: rev-list, status, ls-remote, существование артефактов.
set -u
ENG="/c/Projects/Strata-3060Ti/engine"
KIT="/c/Projects/Strata-3060Ti/llama-kit"
MST="/e/eXample/Documents/Source/Github/Strata-3060Ti/llama-master"
STORE="/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-16_session"
fail=0

echo '=== DoD1: main содержит head апстрима (по последнему fetch) ==='
r=$(git -C "$ENG" rev-list --left-right --count upstream/main...main 2>&1); rc=$?
echo "engine upstream/main...main: $r (rc=$rc)"; [ $rc -eq 0 ] && [ "${r%%	*}" = "0" ] || fail=1
r=$(git -C "$KIT" rev-list --left-right --count origin/master...kit-all-sync 2>&1); rc=$?
echo "llama origin/master...kit-all-sync: $r (rc=$rc)"; [ $rc -eq 0 ] && [ "${r%%	*}" = "0" ] || fail=1

echo '=== DoD5: рабочее дерево пусто везде ==='
for d in "$ENG" "$KIT" "$MST"; do
  n=$(git -C "$d" status --porcelain 2>/dev/null | wc -l)
  echo "  status $d: $n записей"; [ "$n" = "0" ] || fail=1
done

echo '=== DoD5: головки форков (ls-remote) ==='
git -C "$ENG" ls-remote origin refs/heads/main 2>&1 | grep -q '^c50fb30e1' && echo '  origin/main = c50fb30e1 ЕСТЬ' || { echo '  origin/main НЕ c50fb30e1'; fail=1; }
git -C "$KIT" ls-remote fork refs/heads/kit-all-sync 2>&1 | grep -q '^c9f6a82fe' && echo '  fork/kit-all-sync = c9f6a82fe ЕСТЬ' || { echo '  fork/kit-all-sync НЕ c9f6a82fe'; fail=1; }
git -C "$KIT" ls-remote fork refs/heads/master 2>&1 | grep -q '^be116b9a0' && echo '  fork/master = be116b9a0 ЕСТЬ' || { echo '  fork/master НЕ be116b9a0'; fail=1; }

echo '=== страховочные теги ==='
git -C "$ENG" tag -l 'backup/*-2026-11-16' | sed 's/^/  eng /'
git -C "$KIT" tag -l 'backup/*-2026-11-16' | sed 's/^/  kit /'

echo '=== DoD2..4: артефакты в хранилище ==='
for f in report-sync-2026-11-16.md sync1613-live-2026-11-16.log upstream-delta-2026-11-16.md msg-c50fb30e1.txt msg-be116b9a0.txt; do
  [ -s "$STORE/$f" ] && echo "  ЕСТЬ $f ($(stat -c %s "$STORE/$f") Б)" || { echo "  НЕТ/ПУСТО $f"; fail=1; }
done
echo '=== DoD3: вердикт сборки из носителя ==='
python -X utf8 - <<'PY'
import json,sys
p=r"F:\tmp\sync1622-dist\build-measure.json"
try:
    d=json.load(open(p,encoding='utf-8'))
    print('  result:', d.get('result'))
    bs=d.get('binaries') or d.get('bins') or []
    if isinstance(bs,dict): bs=list(bs.values())
    tr=[b.get('this_run') for b in bs if isinstance(b,dict)]
    print('  this_run:', tr if tr else '(поле не найдено — читать файл руками)')
except Exception as e:
    print('  МЕРА НЕ СОСТОЯЛАСЬ:', e); sys.exit(1)
PY
[ $? -eq 0 ] || fail=1

echo "=== ИТОГ: fail=$fail ==="
exit $fail
