#!/bin/bash
# Префлайт перед пушем engine: меряет, чем именно является origin (свой форк или чужой апстрим),
# и печатает ровно то, что уйдёт. Коды: 0 - пуш fast-forward и адрес свой, 1 - не fast-forward
# или адрес не свой (пуш запрещён), 2 - проверка не состоялась (нет каталога/данных).
set -u
REPO="C:/Projects/Strata-3060Ti/engine"
OWNER="bahooo22"
if [ ! -d "$REPO/.git" ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет репозитория $REPO"
  exit 2
fi
echo "=== remote-ы ==="
git -C "$REPO" remote -v || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: remote -v не отработал"; exit 2; }
url=$(git -C "$REPO" remote get-url origin 2>&1)
rc=$?
if [ $rc -ne 0 ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: origin не читается: $url"
  exit 2
fi
echo "origin = $url"
case $url in
  *"$OWNER"*) own=1 ;;
  *) own=0 ;;
esac
git -C "$REPO" fetch origin >/dev/null 2>&1
rc_fetch=$?
if [ $rc_fetch -ne 0 ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: fetch origin вернул rc=$rc_fetch - расхождение мерить нечем"
  exit 2
fi
ahead=$(git -C "$REPO" rev-list --count origin/main..main)
behind=$(git -C "$REPO" rev-list --count main..origin/main)
echo "main против origin/main: вперёд=$ahead назад=$behind"
echo "=== что уйдёт ==="
git -C "$REPO" log --oneline origin/main..main
echo "=== файлы этих коммитов (numstat) ==="
git -C "$REPO" diff --numstat origin/main..main
if [ "$own" = "0" ]; then
  echo "ПУШ ЗАПРЕЩЁН: origin не содержит $OWNER - это чужой репозиторий"
  exit 1
fi
if [ "$ahead" = "0" ]; then
  echo "ПУШ НЕ НУЖЕН: нечего отправлять"
  exit 0
fi
if [ "$behind" != "0" ]; then
  echo "ПУШ ЗАПРЕЩЁН: не fast-forward, позади $behind коммитов - сначала разбираемся с историей"
  exit 1
fi
echo "ВЕРДИКТ: адрес свой, fast-forward, вперёд на $ahead - пуш допустим"
exit 0
