#!/bin/bash
# Префлайт документационного коммита провенена ассета: что в дереве, сколько строк в каждой
# копии README-пары, и переносима ли правка (гейт путей стенда в текстах комплекта).
# Коды: 0 - дерево даёт ровно два изменённых пути и гейт зелёный; 1 - лишний путь или
# красный гейт; 2 - проверка не состоялась (репозиторий не отвечает).
set -u
ENGINE="C:/Projects/Strata-3060Ti/engine"

git -C "$ENGINE" status --porcelain > /tmp/kit481_status.txt || { echo "git status не отработал"; exit 2; }
echo "изменённых путей: $(grep -c . /tmp/kit481_status.txt)"
cat /tmp/kit481_status.txt
echo
echo "--- numstat (для тела коммита) ---"
git -C "$ENGINE" diff --numstat -- packaging/kit/README.ru.md packaging/kit/README.en.md
echo
echo "--- счётчики строк ---"
for f in packaging/kit/README.ru.md packaging/kit/README.en.md; do
  echo "$f: строк=$(wc -l < "$ENGINE/$f") байт=$(wc -c < "$ENGINE/$f")"
done
echo
echo "--- гейт переносимости текстов комплекта ---"
pwsh -NoProfile -File "$ENGINE/packaging/kit/ci/pack_kit.ps1" -TextGate -KitSrc "$ENGINE/packaging/kit" \
  > /tmp/kit481_textgate.txt 2>&1
rc=$?
tail -6 /tmp/kit481_textgate.txt
echo "rc_TextGate=$rc"
n=$(grep -c . /tmp/kit481_status.txt)
if [ "$n" -ne 2 ]; then
  echo "ВЕРДИКТ: изменённых путей=$n, ожидалось 2 - в дереве чужое, коммит отменён"
  exit 1
fi
if [ $rc -ne 0 ]; then echo "ВЕРДИКТ: гейт переносимости красный"; exit 1; fi
echo "ВЕРДИКТ: два пути, гейт зелёный - можно писать тело и коммитить"
exit 0
