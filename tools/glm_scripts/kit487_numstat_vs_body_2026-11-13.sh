#!/usr/bin/env bash
# kit487: пересъёмка numstat после последней правки текстов и печат строк тела с (+N/-M).
# Нужен потому, что правка README.ru.md вносилась уже после того, как тело было написано:
# любое расхождение цифр ловится здесь, глазами, а не после коммита.
# Коды: 0 - цифры тела совпали с numstat по обоим путям; 1 - расхождение; 2 - проверка не состоялась.
set -o pipefail
REPO=C:/Projects/Strata-3060Ti/engine
MSG=.git/MSG_kit486_archive_readme_text
FILES=(packaging/kit/README.ru.md packaging/kit/README.en.md)

cd "$REPO" || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет дерева $REPO"; exit 2; }
[ -s "$MSG" ] || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: тело $MSG пусто или не читается"; exit 2; }

echo "=== git diff --numstat (рабочее дерево против HEAD) ==="
git diff --numstat -- "${FILES[@]}" > E:/tmp/numstat487.txt 2> E:/tmp/numstat487_err.txt
rc_git=$?
[ "$rc_git" = "0" ] || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: git diff вернул rc=$rc_git"; cat E:/tmp/numstat487.txt; exit 2; }
cat E:/tmp/numstat487.txt
# Предупреждения git («LF will be replaced by CRLF») идут в stderr и в numstat-файл не пишутся:
# иначе счётчик строк меряет мусор, а не пути (поймано первым прогоном этой же меры).
w=$(grep -c . E:/tmp/numstat487_err.txt)
[ "$w" = "0" ] || echo "(предупреждений git в stderr: $w - на numstat не влияют)"
n=$(grep -c . E:/tmp/numstat487.txt)
[ "$n" = "2" ] || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: путей в numstat $n, ждали 2"; exit 2; }

echo "=== строки тела с (+N/-M) ==="
grep -n '(+[0-9]*/-[0-9]*)' "$MSG" > E:/tmp/body_nums487.txt
rc_grep=$?
if [ "$rc_grep" != "0" ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: в теле нет ни одной пары (+N/-M) (rc=$rc_grep)"
  exit 2
fi
cat E:/tmp/body_nums487.txt

echo "=== сверка пар по путям ==="
findings=0
for f in "${FILES[@]}"; do
  line=$(grep -F "$f" E:/tmp/numstat487.txt | head -1)
  add=$(printf '%s' "$line" | cut -f1)
  del=$(printf '%s' "$line" | cut -f2)
  body=$(grep -F "$f" E:/tmp/body_nums487.txt | grep -o '(+[0-9]*/-[0-9]*)' | head -1)
  want="(+$add/-$del)"
  if [ "$body" = "$want" ]; then
    echo "  $f: numstat=$want тело=$body - совпало"
  else
    echo "  $f: numstat=$want тело=${body:-нет} - РАСХОЖДЕНИЕ"
    findings=$((findings + 1))
  fi
done
if [ "$findings" != "0" ]; then
  echo "ВЕРДИКТ: расхождений=$findings - тело править до коммита"
  exit 1
fi
echo "ВЕРДИКТ: цифры тела совпадают с numstat (путей=2)"
exit 0
