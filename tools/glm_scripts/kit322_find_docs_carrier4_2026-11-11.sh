#!/usr/bin/env bash
# Четвёртый срез: есть ли у файлов витрины вообще git-история, и что несёт harness.
# Проверяем git log --all по именам и состав harness/docs. Только чтение.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
R='C:/Projects/Strata-3060Ti'

echo "=== история по имени sync-audit во всех деревьях ==="
find "$R" -maxdepth 2 -name .git 2>/dev/null | while read -r g; do
  d=$(dirname "$g")
  n=$(git -C "$d" log --all --oneline --name-only --diff-filter=A 2>/dev/null | grep -c 'sync-audit' || true)
  [ "$n" = "0" ] || echo "  $(basename "$d"): упоминаний sync-audit в добавлениях = $n"
done

echo
echo "=== история по имени upstream/ во всех деревьях ==="
find "$R" -maxdepth 2 -name .git 2>/dev/null | while read -r g; do
  d=$(dirname "$g")
  n=$(git -C "$d" log --all --oneline --name-only 2>/dev/null | grep -c 'docs/upstream/' || true)
  [ "$n" = "0" ] || echo "  $(basename "$d"): путей docs/upstream/ в истории = $n"
done

echo
echo "=== harness: состав docs в индексе ==="
git -C "$R/harness" ls-files 'docs/*' | sed 's/^/  /'
echo "=== harness: что в индексе похоже на reports ==="
git -C "$R/harness" ls-files | grep -i report | sed 's/^/  /' | head -20

echo
echo "=== витрина docs: верхний уровень и каталоги ==="
ls -1 "$R/docs" | sed 's/^/  /'

echo
echo "=== есть ли .git где-нибудь глубже в docs ==="
find "$R/docs" -maxdepth 3 -name '.git*' -printf '  %p\n' 2>/dev/null | head
