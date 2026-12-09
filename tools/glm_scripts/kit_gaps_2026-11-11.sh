#!/usr/bin/env bash
# Часть 4.1: что РЕАЛЬНО не покрыто main по содержанию (git cherry «+»), и какими файлами.
# Нужен перед слиянием в kit-all: «ветка вне main по предковости» НЕ равно «содержимого
# нет в main» — у merge-веток patch-id часто уже сидит в рабочей ветке, и наоборот.
set -u
ENGINE=${1:-C:/Projects/Strata-3060Ti/engine}
cd "$ENGINE" || exit 2
for b in "${@:2}"; do
  echo "=================== $b"
  git log -1 --format='tip: %h %cs %s' "$b"
  echo "-- коммиты вне main --"
  git log --format='  %h %cs %s' main.."$b"
  echo "-- patch-id не покрыт в main (+) --"
  git cherry main "$b" | grep '^+' || echo "  (нет: всё содержимое уже в main)"
  echo "-- файлы, которых нет в main --"
  git diff --stat main..."$b" | tail -25
done
