#!/usr/bin/env bash
# Дельта апстримов и проверка конфликтов без изменения рабочего дерева.
#
# Меряются обе пары:
#   llama.cpp  : kit-all-sync и bench-3060ti против origin/master
#   Strata     : main и kit-all против upstream/main
# Для каждой ветки: число апстрим-коммитов позади, число наших коммитов впереди,
# пересечение файлов (наши правки против апстрим-правок) и результат dry-run слияния
# через `git merge-tree --write-tree` (он не трогает индекс, дерево и refs).
#
# Коды: 0 - конфликтов нет ни в одной проверенной паре; 1 - хотя бы в одной есть
# конфликтующий файл; 2 - проверка не состоялась (нет репы, нет нужного ref,
# merge-tree недоступен в этой версии git).
set -u
V="git version $(git --version | sed 's/^git version //')"
echo "$V"
case "$(git --version | sed 's/[^0-9]//g' | cut -c1-5)" in
  *) git merge-tree --help >/dev/null 2>&1 || { echo "НЕСОСТОЯЛОСЬ: merge-tree не поддерживается"; exit 2; } ;;
esac

conflicts_total=0
dead=0
checked=0

check_pair() {
  local repo="$1" ours="$2" theirs="$3" label="$4"
  if [ ! -d "$repo" ]; then
    echo "НЕСОСТОЯЛОСЬ: нет репы $repo"; dead=$((dead+1)); return
  fi
  git -C "$repo" rev-parse --verify -q "$ours" >/dev/null || { echo "НЕСОСТОЯЛОСЬ: нет ref $ours в $repo"; dead=$((dead+1)); return; }
  git -C "$repo" rev-parse --verify -q "$theirs" >/dev/null || { echo "НЕСОСТОЯЛОСЬ: нет ref $theirs в $repo"; dead=$((dead+1)); return; }

  local base behind ahead
  base=$(git -C "$repo" merge-base "$ours" "$theirs")
  behind=$(git -C "$repo" rev-list --count "$ours".."$theirs")
  ahead=$(git -C "$repo" rev-list --count "$theirs".."$ours")
  git -C "$repo" diff --name-only "$base".."$theirs" > "/tmp/theirs_$label.txt"
  git -C "$repo" diff --name-only "$base".."$ours"   > "/tmp/ours_$label.txt"
  local tfiles ofiles inter
  tfiles=$(grep -c . "/tmp/theirs_$label.txt" || true)
  ofiles=$(grep -c . "/tmp/ours_$label.txt" || true)
  sort -u "/tmp/theirs_$label.txt" -o "/tmp/theirs_$label.txt"
  sort -u "/tmp/ours_$label.txt" -o "/tmp/ours_$label.txt"
  comm -12 "/tmp/theirs_$label.txt" "/tmp/ours_$label.txt" > "/tmp/inter_$label.txt"
  inter=$(grep -c . "/tmp/inter_$label.txt" || true)

  echo "--- $label: $ours против $theirs"
  echo "база $base"
  echo "апстрим-коммитов позади=$behind наших впереди=$ahead"
  echo "файлов тронуто апстримом=$tfiles нами=$ofiles пересечение=$inter"
  if [ "$inter" != "0" ]; then
    sed 's/^/  совпало: /' "/tmp/inter_$label.txt"
  fi

  local mt_out mt_rc
  mt_out=$(git -C "$repo" merge-tree --write-tree --name-only "$ours" "$theirs" 2>/tmp/mt_err_$label.txt)
  mt_rc=$?
  if [ "$mt_rc" = "0" ]; then
    echo "dry-run слияния: конфликтов нет"
  elif [ "$mt_rc" = "1" ]; then
    echo "dry-run слияния: ЕСТЬ КОНФЛИКТЫ (rc=1)"
    printf '%s\n' "$mt_out" | sed -n '2,40p'
    conflicts_total=$((conflicts_total+1))
  else
    echo "НЕСОСТОЯЛОСЬ: merge-tree вернул rc=$mt_rc"
    sed -n '1,5p' "/tmp/mt_err_$label.txt"
    dead=$((dead+1))
  fi
  checked=$((checked+1))
}

check_pair "C:/Projects/Strata-3060Ti/llama.cpp" "kit-all-sync" "origin/master" "llama_kit_all_sync"
check_pair "C:/Projects/Strata-3060Ti/llama.cpp" "bench-3060ti" "origin/master" "llama_bench"
check_pair "C:/Projects/Strata-3060Ti/engine"    "main"         "upstream/main" "strata_main"
check_pair "C:/Projects/Strata-3060Ti/engine"    "kit-all"      "upstream/main" "strata_kit_all"

echo "ИТОГ: пар проверено=$checked пар с конфликтами=$conflicts_total несостоявшихся=$dead"
if [ "$dead" != "0" ]; then echo "ВЕРДИКТ: проверка не состоялась"; exit 2; fi
if [ "$conflicts_total" != "0" ]; then echo "ВЕРДИКТ: есть конфликты"; exit 1; fi
echo "ВЕРДИКТ: конфликтов нет"
exit 0
