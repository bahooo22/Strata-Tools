#!/bin/bash
# Коммит удаления унаследованных workflow в bench-3060ti по ритуалу: скан тела ДО коммита,
# сверка индекса, git commit -F, повторный скан уже живого тела, артефакт msg-<hash>.txt,
# удаление черновика. Пуш здесь не выполняется - он отдельной командой и отдельным словом.
# Коды: 0 - коммит есть, оба скана чистые, черновик испарился; 1 - скан нашёл или цифры не сверились;
# 2 - проверка не состоялась (нет тела, пустой индекс, коммит не создан).
set -u
REPO="C:/Projects/Strata-3060Ti/llama.cpp"
MSG="$REPO/.git/MSG_kit469_workflows_bench"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
STORE="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-13_session"
if [ ! -s "$MSG" ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет тела $MSG"
  exit 2
fi
if [ ! -f "$LEAK" ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет меры $LEAK"
  exit 2
fi
if [ ! -d "$STORE" ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет хранилища $STORE"
  exit 2
fi
echo "тело: байт=$(wc -c < "$MSG") строк=$(wc -l < "$MSG")"
staged=$(git -C "$REPO" diff --cached --name-only | wc -l)
unstaged=$(git -C "$REPO" diff --name-only | wc -l)
echo "индекс: путей=$staged  незакоммиченных правок поверх индекса=$unstaged"
if [ "$staged" != "51" ] || [ "$unstaged" != "0" ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: ожидались 51 путь в индексе и пустое дерево правок"
  exit 2
fi
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$LEAK" --prose "$MSG"
rc=$?
echo "rc скана тела до коммита=$rc"
if [ $rc -ne 0 ]; then
  echo "ОТКАЗ: скан не чистый (rc=$rc) - коммита не будет"
  exit 1
fi
git -C "$REPO" -c user.name='BaHooo' -c user.email='160755864+bahooo22@users.noreply.github.com' \
  commit -q -F "$MSG"
rc_commit=$?
if [ $rc_commit -ne 0 ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: git commit вернул rc=$rc_commit"
  exit 2
fi
short=$(git -C "$REPO" rev-parse --short HEAD)
echo "коммит: $short  $(git -C "$REPO" log -1 --format=%s)"
echo "=== numstat после коммита (сверка с телом) ==="
git -C "$REPO" show --numstat --format= HEAD | awk '{a+=$1; d+=$2; n++} END {printf "файлов=%d  строк=+%d/-%d\n", n, a, d}'
git -C "$REPO" log -1 --format=%B > "E:/tmp/body_kit469.txt"
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$LEAK" --prose "E:/tmp/body_kit469.txt"
rc_after=$?
echo "rc скана живого тела=$rc_after  байт=$(wc -c < "E:/tmp/body_kit469.txt")"
if [ $rc_after -ne 0 ]; then
  echo "ОТКАЗ: находки в уже закоммиченном теле (rc=$rc_after) - чинить amend-ом"
  exit 1
fi
cp "E:/tmp/body_kit469.txt" "$STORE/msg-$short.txt"
rc_cp=$?
echo "артефакт: $STORE/msg-$short.txt rc=$rc_cp байт=$(wc -c < "$STORE/msg-$short.txt" 2>/dev/null)"
if [ $rc_cp -ne 0 ]; then
  exit 2
fi
rm -f "$MSG"
left=$(ls "$REPO/.git/"MSG_* 2>/dev/null | wc -l)
echo "черновиков .git/MSG_* после уборки=$left"
echo "дерево после коммита: $(git -C "$REPO" status --porcelain=v1 | wc -l) изменённых путей"
if [ "$left" != "0" ]; then
  exit 1
fi
echo "ИТОГ: коммит $short собран, оба скана чистые, артефакт на месте"
exit 0
