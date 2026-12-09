#!/usr/bin/env bash
# Ритуал коммита правки носителя в harness: сверка цифр -> leakcheck -> add -> commit -F ->
# приёмка тела -> артефакт msg-<hash>.txt -> уборка .git/MSG_*.
# Пуш здесь не выполняется.
set -u
H=/c/Projects/Strata-3060Ti/harness
BODY="$H/.git/MSG_carrier-redirect-1211"
L=/e/eXample/Documents/Source/Github/leakcheck/leakcheck.py
SESS="/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-12_session"
NAME="BaHooo"
EMAIL="160755864+bahooo22@users.noreply.github.com"

FILES=(config/strata-coder-64k.json config/strata-coder-80k.json config/strata-coder-96k.json
       config/strata-coder-128k.json config/strata-coder-160k.json config/strata-coder-224k.json
       config/strata-kitall-96k-super.json config/strata-kitall-96k-fa-super.json
       config/strata-kitall-128k-super.json config/strata-kitall-128k-fa-super.json
       README.md README_en.md)

echo "== 0. тело существует и читается =="
[ -s "$BODY" ] || { echo "ОТКАЗ: нет тела $BODY"; exit 2; }
echo "  байт тела: $(wc -c < "$BODY")  строк: $(wc -l < "$BODY")"

echo ""
echo "== 1. numstat переснят ПОСЛЕ всех правок (сверка пар из тела) =="
git -C "$H" diff --numstat -- "${FILES[@]}" | tee /e/tmp/carrier-redirect-numstat-before.txt
echo "  ожидаем: 10 профилей 3 3, README.md 3 2, README_en.md 3 2"
n33=$(git -C "$H" diff --numstat -- config | awk '$1==3 && $2==3' | wc -l)
nreadme=$(git -C "$H" diff --numstat -- README.md README_en.md | awk '$1==3 && $2==2' | wc -l)
echo "  совпало профилей 3/3: $n33 (ожидаем 10)  README 3/2: $nreadme (ожидаем 2)"
if [ "$n33" != "10" ] || [ "$nreadme" != "2" ]; then
  echo "ОТКАЗ: цифры тела не сходятся с диффом - правь тело, не коммить"
  exit 3
fi

echo ""
echo "== 2. leakcheck по телу (последний вызов перед коммитом) =="
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$L" --prose "$BODY"
rc=$?
echo "  leakcheck rc=$rc  размер входа: $(wc -c < "$BODY") байт"
if [ "$rc" != "0" ]; then
  echo "  rc=1 - находки; rc=2 - проверка не состоялась. Коммита нет."
  exit "$rc"
fi

echo ""
echo "== 3. add по именам + инвентарь индекса =="
git -C "$H" add -- "${FILES[@]}" || { echo "ОТКАЗ: git add"; exit 4; }
staged=$(git -C "$H" diff --cached --name-only | wc -l)
echo "  в индексе файлов: $staged (ожидаем 12)"
git -C "$H" status --short | head -20
[ "$staged" = "12" ] || { echo "ОТКАЗ: в индексе не 12 файлов"; exit 5; }

echo ""
echo "== 4. commit -F =="
git -C "$H" -c "user.name=$NAME" -c "user.email=$EMAIL" commit -F "$BODY"
echo "  commit rc=$?"
git -C "$H" log -1 --format="%h %p %s"

echo ""
echo "== 5. цифры после коммита (git show --numstat) =="
git -C "$H" show --numstat --format= HEAD | tee /e/tmp/carrier-redirect-numstat-after.txt

echo ""
echo "== 6. приёмка тела: тот же leakcheck по git log -1 --format=%B =="
git -C "$H" log -1 --format=%B > /e/tmp/carrier-redirect-body-committed.txt
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$L" --prose /e/tmp/carrier-redirect-body-committed.txt
rc2=$?
echo "  leakcheck(commit body) rc=$rc2  размер входа: $(wc -c < /e/tmp/carrier-redirect-body-committed.txt) байт"

echo ""
echo "== 7. артефакт RU+EN в каталог сессии =="
SHORT=$(git -C "$H" rev-parse --short HEAD)
cp "$BODY" "$SESS/msg-$SHORT.txt"
echo "  $(ls -l "$SESS/msg-$SHORT.txt" | awk '{print $5" байт"}')  $SESS/msg-$SHORT.txt"

echo ""
echo "== 8. уборка =="
rm -f "$H"/.git/MSG_carrier-redirect-1211
echo "  .git/MSG_* осталось: $(ls "$H"/.git/MSG_* 2>/dev/null | wc -l) (ожидаем 0)"
echo "  git status --porcelain: [$(git -C "$H" status --porcelain | head -3)]  строк: $(git -C "$H" status --porcelain | wc -l)"
[ "$rc2" = "0" ] || echo "  ВНИМАНИЕ: тело в истории дало rc=$rc2 - разбираться сейчас"
