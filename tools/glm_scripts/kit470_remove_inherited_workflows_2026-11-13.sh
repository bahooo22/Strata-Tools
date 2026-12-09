#!/bin/bash
# Удаление унаследованных от апстрима workflow-файлов из ветки bench-3060ti форка llama.cpp.
# Повод (первичник): пуш dc171e129 13.11 в 16:54Z поднял в этой ветке прогон build-cann.yml
# (id 43467376805, событие push) - компиляция ушла на пуше, хотя требование «только по требованию».
# Способ берётся из прецедента 39628e5a4 для kit-all-sync: чужие .yml удаляются, наши имена и
# инертные *.disabled остаются.
# Коды: 0 - удаление снято в индекс и посчитано, 1 - предпосылки не выдержаны (индекс не пуст,
# ветка не та, файлы не удалились), 2 - проверка не состоялась (нет репозитория/данных).
set -u
REPO="C:/Projects/Strata-3060Ti/llama.cpp"
BR="bench-3060ti"
OURS="kit-build-cuda.yml kit-build.yml kit-release.yml"
OUT="E:/tmp/out_kit470_numstat.txt"
if [ ! -d "$REPO/.git" ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет репозитория $REPO"
  exit 2
fi
head_now=$(git -C "$REPO" rev-parse --abbrev-ref HEAD)
rc=$?
if [ $rc -ne 0 ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: HEAD не читается (rc=$rc)"
  exit 2
fi
if [ "$head_now" != "$BR" ]; then
  echo "ОТКАЗ: HEAD=$head_now, нужно $BR - в чужое дерево не пишу"
  exit 1
fi
dirty=$(git -C "$REPO" status --porcelain=v1 | wc -l)
if [ "$dirty" != "0" ]; then
  echo "ОТКАЗ: в дереве $dirty изменённых путей - сначала разобраться, чужие они или мои"
  exit 1
fi
staged=$(git -C "$REPO" diff --cached --name-only | wc -l)
if [ "$staged" != "0" ]; then
  echo "ОТКАЗ: индекс уже содержит $staged путей - мои файлы перемешались бы с чужими"
  exit 1
fi
echo "tip до правки: $(git -C "$REPO" rev-parse --short HEAD) (откат: git revert этого коммита)"
files=$(git -C "$REPO" ls-tree --name-only -r "$BR" .github/workflows/)
if [ -z "$files" ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: ls-tree по $BR пуст - мерить нечем"
  exit 2
fi
remove=""
keep=""
for f in $files; do
  b=${f##*/}
  case $b in
    *.disabled) keep="$keep $b"; continue ;;
  esac
  mine=0
  for o in $OURS; do
    [ "$b" = "$o" ] && mine=1
  done
  if [ "$mine" = "1" ]; then
    keep="$keep $b"
  else
    remove="$remove $f"
  fi
done
n_remove=$(printf '%s\n' $remove | grep -c 'workflows/')
n_keep=$(printf '%s\n' $keep | grep -c '\.' )
echo "к удалению=$n_remove  остаётся=$n_keep (наши имена и инертные .disabled)"
echo "остаётся так: $keep"
if [ "$n_remove" = "0" ]; then
  echo "ОТКАЗ: удалять нечего - предпосылка (52 чужих файла) не подтвердилась"
  exit 1
fi
# Отказ при первом же незакоммиченном расхождении: git rm сам говорит, если файл изменён.
# shellcheck disable=SC2086
git -C "$REPO" rm -q $remove
rc_rm=$?
if [ $rc_rm -ne 0 ]; then
  echo "ОТКАЗ: git rm вернул rc=$rc_rm - возвращаю дерево и индекс к состоянию до правки"
  git -C "$REPO" reset -q
  git -C "$REPO" checkout HEAD -- .github/workflows
  echo "восстановлено workflow-файлов=$(git -C "$REPO" ls-tree --name-only -r HEAD .github/workflows/ | wc -l)"
  exit 1
fi
git -C "$REPO" diff --cached --numstat > "$OUT"
rc_num=$?
if [ $rc_num -ne 0 ] || [ ! -s "$OUT" ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: numstat пуст или rc=$rc_num"
  exit 2
fi
staged_after=$(git -C "$REPO" diff --cached --name-only | wc -l)
added=$(awk '{a+=$1} END {print a+0}' "$OUT")
deleted=$(awk '{a+=$2} END {print a+0}' "$OUT")
echo "в индексе путей=$staged_after  строк: +$added/-$deleted"
if [ "$staged_after" != "$n_remove" ]; then
  echo "РАСХОЖДЕНИЕ: удалено файлов=$n_remove, а в индексе путей=$staged_after"
  exit 1
fi
echo "ИТОГ: удаление лежит в индексе, ждёт тела коммита и скана"
exit 0
