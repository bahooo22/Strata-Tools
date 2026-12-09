#!/usr/bin/env bash
# kit482: ритуальный коммит README-пары про провенение выложенного ассета (engine main).
# Гейты до коммита: git add по двум именам, в индексе ровно 2 пути этой правки, дерево вне
# индекса пусто, тело читается, leakcheck по телу даёт rc=0. После коммита: numstat сверяется
# с телом, живое тело сканируется вторично, артефакт msg-<hash>.txt кладётся в хранилище glm,
# свой черновик удаляется. Черновиков .git/MSG_* в этом дереве много чужих - меряется
# удаление ровно своего файла.
# Коды: 0 - коммит собран и принят; 1 - гейт не пройден; 2 - проверка не состоялась.
set -o pipefail
REPO=C:/Projects/Strata-3060Ti/engine
MSG=.git/MSG_kit482_asset_provenance_doc
STORE=E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-13_session
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
CHECK=C:/Users/eXample/.qoder/skills/russian-commit-body-ritual/scripts/check_body.py
FILES=(packaging/kit/README.ru.md packaging/kit/README.en.md)

cd "$REPO" || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет дерева $REPO"; exit 2; }

git add -- "${FILES[@]}" || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: git add отказал"; exit 2; }
staged=$(git diff --cached --name-only | wc -l)
dirty=$(git status --porcelain | grep -vc '^[MARCUD]  ' || true)
if [ "$staged" != "2" ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: в индексе $staged путей, ждали 2"
  git diff --cached --name-only
  exit 2
fi
if [ "$dirty" != "0" ]; then
  echo "ВЕРДИКТ: вне индекса есть правки ($dirty путей) - сначала их разобрать"
  git status --porcelain | grep -v '^[MARCUD]  ' | head -5
  exit 1
fi
if [ ! -s "$MSG" ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: тело $MSG пусто или не читается"
  exit 2
fi
echo "тело: байт=$(wc -c < "$MSG") строк=$(wc -l < "$MSG") | в индексе путей=$staged"

PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$LEAK" --prose "$MSG" > E:/tmp/out_leak482_pre.txt 2>&1
rc_leak=$?
echo "leakcheck до коммита: rc=$rc_leak вывод: $(tail -1 E:/tmp/out_leak482_pre.txt)"
if [ "$rc_leak" != "0" ]; then
  echo "ВЕРДИКТ: скан тела не чист (rc=$rc_leak) - коммит не делается"
  head -20 E:/tmp/out_leak482_pre.txt
  exit 1
fi

git -c user.name='BaHooo' -c user.email='160755864+bahooo22@users.noreply.github.com' \
    commit -q -F "$MSG"
rc_commit=$?
if [ "$rc_commit" != "0" ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: git commit вернул rc=$rc_commit"
  exit 2
fi
echo "коммит: $(git log -1 --format='%h %p %s')"
echo "=== numstat после коммита ==="
git show --numstat --format= HEAD

git log -1 --format=%B > E:/tmp/body_kit482.txt
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$LEAK" --prose E:/tmp/body_kit482.txt > E:/tmp/out_leak482_post.txt 2>&1
rc_post=$?
echo "leakcheck живого тела: rc=$rc_post байт_тела=$(wc -c < E:/tmp/body_kit482.txt) вывод: $(tail -1 E:/tmp/out_leak482_post.txt)"

PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$CHECK" "$MSG" --head > E:/tmp/out_check482.txt 2>&1
rc_check=$?
echo "сверка тела с HEAD: rc=$rc_check $(tail -1 E:/tmp/out_check482.txt)"

SHORT=$(git rev-parse --short HEAD)
cp "$MSG" "$STORE/msg-$SHORT.txt"
echo "артефакт: $STORE/msg-$SHORT.txt байт=$(wc -c < "$STORE/msg-$SHORT.txt")"

rm -f "$MSG"
if [ -e "$MSG" ]; then
  echo "ВЕРДИКТ: черновик $MSG не удалён"
  exit 1
fi
echo "черновик удалён: свой файл отсутствует"
echo "дерево после коммита: $(git status --porcelain | wc -l) изменённых путей"

if [ "$rc_post" != "0" ] || [ "$rc_check" != "0" ]; then
  echo "ВЕРДИКТ: коммит есть, но приёмка тела не зелёная (post=$rc_post check=$rc_check)"
  exit 1
fi
echo "ВЕРДИКТ: коммит принят"
exit 0
