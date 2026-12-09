#!/usr/bin/env bash
# Гейт тела merge-коммита: цифры по merge-диффу + утечки. Read-only, ничего не пишет в git.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

R='C:/Projects/Strata-3060Ti'
K="$R/llama-kit"
BODY="$R/llama.cpp/.git/MSG_kitall-sync3-20261111"
LEAK='E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py'
CHECK='E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/kit322_merge_body_check.py'

echo "=== вход ==="
wc -l -c "$BODY"
echo "HEAD = $(git -C "$K" log -1 --format='%h %p %s')"
echo "родителей HEAD: $(git -C "$K" log -1 --format='%P' | wc -w) (2 = мерж)"
echo "индекс непустой (строк): $(git -C "$K" diff --cached --name-only | wc -l) - для --amend обязан быть 0"
echo "грязное дерево (строк): $(git -C "$K" status --porcelain | wc -l)"

echo
echo "=== сверка цифр тела с git diff --numstat HEAD^1 HEAD ==="
python -X utf8 "$CHECK" "$BODY"
rc_body=$?
echo "  rc_body=$rc_body"

echo
echo "=== контроль самого мержа: что внесено против каждой из вершин ==="
echo "paths HEAD^1..HEAD  = $(git -C "$K" diff --numstat HEAD^1 HEAD | wc -l)"
echo "paths HEAD^2..HEAD  = $(git -C "$K" diff --numstat HEAD^2 HEAD | wc -l)"
echo "behind origin/master= $(git -C "$K" rev-list --count HEAD..origin/master)"
echo "ahead origin/master = $(git -C "$K" rev-list --count origin/master..HEAD)"

echo
echo "=== leakcheck ==="
python -X utf8 "$LEAK" --version
python -X utf8 "$LEAK" --prose "$BODY"
rc_leak=$?
echo "  rc_leak=$rc_leak"

if [ $rc_body -eq 0 ] && [ $rc_leak -eq 0 ]; then
  echo "=== ГЕЙТ ЗЕЛЁНЫЙ: тело можно amend-ить ==="
  exit 0
fi
echo "=== ГЕЙТ КРАСНЫЙ: rc_body=$rc_body rc_leak=$rc_leak ==="
exit 1
