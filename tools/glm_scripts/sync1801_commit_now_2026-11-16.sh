#!/bin/bash
# Коммит правки -TextGate + артефакт msg-<hash>.txt + уборка MSG_* в том же прогоне.
set -u
BODY='C:/Projects/Strata-3060Ti/engine/.git/MSG_sync1760_textgate_waiver'
STORE='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-16_session'
cd 'C:/Projects/Strata-3060Ti/engine' || exit 2
echo '=== identity верхнего коммита (для сверки) ==='
git log -1 --format='%an <%ae>'
git add packaging/kit/ci/pack_kit.ps1
echo '=== индекс перед коммитом (чужого быть не должно) ==='
git status --short
git commit -F "$BODY"
rc=$?
echo "commit rc=$rc"
[ $rc -ne 0 ] && exit $rc
echo '=== верхний коммит ==='
git log -1 --format='%h %p %s'
echo '=== numstat после коммита ==='
git show --numstat --format= HEAD
SHORT=$(git rev-parse --short HEAD)
cp "$BODY" "$STORE/msg-$SHORT.txt"
echo "=== артефакт: $STORE/msg-$SHORT.txt ==="
wc -c "$STORE/msg-$SHORT.txt"
rm -f "$BODY"
echo '=== остаток MSG_* в .git (моих быть не должно) ==='
ls .git/MSG_* 2>/dev/null | wc -l
echo '=== git status --porcelain ==='
git status --porcelain
