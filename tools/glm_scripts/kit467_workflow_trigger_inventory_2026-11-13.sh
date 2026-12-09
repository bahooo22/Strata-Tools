#!/bin/bash
# Инвентарь workflow-файлов и их триггеров по трём веткам форка llama.cpp + одна ветка Страты.
# Зачем: пуш документации в bench-3060ti поднял прогон build-cann.yml (событие push) - значит
# унаследованные от апстрима файлы жилы в этой ветке, хотя в kit-all-sync их уже удаляли.
# Мера печатает для каждой ветки число файлов и список тех, у кого есть `push` или `schedule`.
# Коды: 0 - инвентарь снят, 1 - найдены реактивные компиляции (есть что чинить), 2 - проверка не состоялась.
set -u
LLAMA="C:/Projects/Strata-3060Ti/llama.cpp"
ENGINE="C:/Projects/Strata-3060Ti/engine"
bad=0
for spec in "llama:master" "llama:kit-all-sync" "llama:bench-3060ti"; do
  repo=${spec%%:*}; br=${spec##*:}
  case $repo in
    llama) dir="$LLAMA" ;;
    engine) dir="$ENGINE" ;;
    *) echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: неизвестный репозиторий $repo"; exit 2 ;;
  esac
  files=$(git -C "$dir" ls-tree --name-only -r "$br" .github/workflows/ 2>/dev/null)
  rc=$?
  if [ $rc -ne 0 ]; then
    echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: $repo $br ls-tree rc=$rc"
    exit 2
  fi
  n=$(printf '%s' "$files" | grep -c 'workflows/' )
  echo "== $repo $br: workflow-файлов=$n"
  reactive=0
  for f in $files; do
    case $f in *.disabled) continue ;; esac
    body=$(git -C "$dir" show "$br:$f" 2>/dev/null)
    [ -z "$body" ] && { echo "  ПРОВЕРКА НЕ СОСТОЯЛАСЬ: $f пусто"; exit 2; }
    trig=$(printf '%s\n' "$body" | sed -n '/^on:/,/^[^ ]/p' | tr -d ' ')
    kinds=""
    case $trig in *"push:"*) kinds="$kinds push" ;; esac
    case $trig in *"schedule:"*) kinds="$kinds schedule" ;; esac
    case $trig in *"workflow_dispatch:"*) kinds="$kinds dispatch" ;; esac
    case $trig in *"pull_request:"*) kinds="$kinds pull_request" ;; esac
    case $kinds in
      *push*|*schedule*)
        echo "  РЕАКТИВНЫЙ:${kinds}  ${f##*/}"
        reactive=$((reactive + 1))
        ;;
    esac
  done
  echo "  итого с push/schedule: $reactive"
  [ "$reactive" -gt 0 ] && bad=1
done
echo "== engine main (для сравнения)"
for f in $(git -C "$ENGINE" ls-tree --name-only -r main .github/workflows/); do
  printf '  %s ->' "${f##*/}"
  git -C "$ENGINE" show "main:$f" | sed -n '/^on:/,/^[^ ]/p' | tr -d ' \n'
  echo
done
case $bad in
  0) echo "ВЕРДИКТ: реактивных компиляций в ветках llama нет"; exit 0 ;;
  1) echo "ВЕРДИКТ: есть ветки с push/schedule-компиляциями - чинить"; exit 1 ;;
  *) echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ"; exit 2 ;;
esac
