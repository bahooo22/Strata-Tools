#!/usr/bin/env bash
# Шаг 5-8 ритуала для merge-коммита: amend тела, пост-скан, артефакт RU+EN, уборка MSG_*.
#
# Guard: amend повторяет команду - и каждый раз это новый коммит (обновляется committer date),
# то есть повторный прогон молча пересоздал бы хеш и рассогласовал имя артефакта msg-<hash>.txt.
# Поэтому сначала сверка: если тело HEAD уже равно файлу - ничего не делаем.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

R='C:/Projects/Strata-3060Ti'
K="$R/llama-kit"
BODY="$R/llama.cpp/.git/MSG_kitall-sync3-20261111"
STORE='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
LEAK='E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py'

git -C "$K" log -1 --format=%B > /tmp/kitall_merge_now.txt
if diff -q /tmp/kitall_merge_now.txt "$BODY" > /dev/null; then
  echo "тело HEAD уже совпадает с файлом - amend не нужен"
  echo "HEAD = $(git -C "$K" log -1 --format='%h %p %s')"
  exit 0
fi

echo "=== индекс иparents перед amend ==="
echo "ветки и их upstream (пустой upstream = локальная, amend не переписывает запушенное):"
git -C "$K" for-each-ref --format='  %(refname:short) -> %(upstream:short) %(upstream:track)' \
  refs/heads/kit-all refs/heads/kit-all-sync refs/heads/master
echo "индекс (строк): $(git -C "$K" diff --cached --name-only | wc -l) - обязано быть 0"
echo "до: $(git -C "$K" log -1 --format='%h %p %s')"

git -C "$K" commit --amend -F "$BODY"
rc=$?
echo "  amend rc=$rc"
[ $rc -ne 0 ] && { echo "ОТКАЗ: amend не прошёл"; exit 1; }

echo
echo "после: $(git -C "$K" log -1 --format='%h %p %s')"
SHORT="$(git -C "$K" rev-parse --short HEAD)"
echo "родителей после: $(git -C "$K" log -1 --format='%P' | wc -w) (2 = мерж сохранён)"
echo "дерево то же, что до amend: $(git -C "$K" rev-parse HEAD^{tree})"
echo "numstat HEAD^1 HEAD: путей $(git -C "$K" diff --numstat HEAD^1 HEAD | wc -l)"
echo "behind origin/master = $(git -C "$K" rev-list --count HEAD..origin/master)"

echo
echo "=== пост-скан ушедшего тела ==="
git -C "$K" log -1 --format=%B > /tmp/kitall_merge_body.txt
wc -l -c /tmp/kitall_merge_body.txt
python -X utf8 "$LEAK" --prose /tmp/kitall_merge_body.txt
rc_leak=$?
echo "  rc_leak=$rc_leak"

echo
echo "=== артефакт ==="
cp "$BODY" "$STORE/msg-$SHORT.txt" && echo "  сохранён: $STORE/msg-$SHORT.txt"
ls -l --time-style=+%H:%M:%S "$STORE/msg-$SHORT.txt" | awk '{print "  ", $5, $6, $7, $8}'

echo
echo "=== уборка ==="
rm -f "$BODY"
echo "своих MSG_* в llama.cpp/.git: $(ls "$R/llama.cpp/.git/"MSG_* 2>/dev/null | wc -l)"
echo "грязное дерево после (строк): $(git -C "$K" status --porcelain | wc -l)"
echo "kit-all      -> $(git -C "$K" rev-parse --short kit-all)"
echo "kit-all-sync -> $(git -C "$K" rev-parse --short kit-all-sync)"

if [ $rc_leak -eq 0 ]; then
  echo "=== КОММИТ ГОТОВ: тело RU+EN в истории, артефакт на месте ==="
  exit 0
fi
echo "=== НАХОДКА В УШЕДШЕМ ТЕЛЕ: rc_leak=$rc_leak - чинить правкой и переснимать amend ==="
exit 1
