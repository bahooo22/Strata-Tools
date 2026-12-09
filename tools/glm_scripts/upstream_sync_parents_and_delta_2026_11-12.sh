#!/usr/bin/env bash
# Мерка 5: (а) на какой именно апстрим-коммит синчился kit-all-sync сегодня;
# (б) какие 22 строки есть в origin/main Страты и нет в локальном HEAD (нужно перед пушем).
set -u
S="/c/Projects/Strata-3060Ti"
L="$S/llama.cpp"
E="$S/engine"

echo "##### llama.cpp: синк-коммиты и их вторые родители #####"
for c in 9eea01094 578e2c059 c8b1899f9; do
  echo "  $c  parents: $(git -C "$L" log -1 --format='%p' "$c")"
  echo "      subject: $(git -C "$L" log -1 --format='%cd %s' --date=iso "$c")"
  second=$(git -C "$L" log -1 --format='%P' "$c" | awk '{print $2}')
  if [ -n "$second" ]; then
    echo "      2-й родитель: $(git -C "$L" log -1 --format='%h %cd %s' --date=iso "$second")"
    echo "      предок a8575a3ef? $(git -C "$L" merge-base --is-ancestor a8575a3ef "$second" && echo ДА || echo НЕТ)"
  else
    echo "      родитель один (не мерж)"
  fi
done
echo "  те 5 коммитов, что между базой ветки и a8575a3ef:"
git -C "$L" log --format='      %h %cd %s' --date=iso 81f21f4b2..a8575a3ef

echo
echo "##### Страта: содержательная дельта origin/main против локального HEAD #####"
echo "  только строки, которые есть в origin/main и отсутствуют в HEAD (+):"
git -C "$E" diff HEAD..origin/main | grep -c '^+'
echo "  по файлам (только файлы с добавлением в origin/main):"
git -C "$E" diff --numstat HEAD..origin/main | awk '$1>0 {print "      " $0}'
echo "  сами добавленные строки (с якорями файлов):"
git -C "$E" diff -U0 HEAD..origin/main | awk '/^\+\+\+ /{f=$2} /^\+[^+]/{print "      " f ": " substr($0,2,110)}' | head -30
