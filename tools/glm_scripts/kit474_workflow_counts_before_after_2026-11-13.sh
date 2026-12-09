#!/usr/bin/env bash
# kit474: сколько workflow лежало в bench-3060ti до удаления и сколько осталось,
# с разбивкой по триггерам. Снимается по деревьям двух коммитов, а не по памяти:
# «до» = dc171e129 (последний коммит перед удалением), «после» = 0b745627e (самое удаление).
# Коды: 0 - снимок снят и после удаления файлов, запускающихся самим пушем, нет;
# 1 - такие файлы остались; 2 - проверка не состоялась.
set -o pipefail
REPO=C:/Projects/Strata-3060Ti/llama.cpp
BEFORE=dc171e129
AFTER=0b745627e

for c in "$BEFORE" "$AFTER"; do
  if ! git -C "$REPO" cat-file -e "$c^{commit}" 2>/dev/null; then
    echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: коммит $c не читается в $REPO"
    exit 2
  fi
done

count_kinds() {  # $1 = коммит; печатает четыре числа: всего, сами, по требованию, без триггера
  local tot=0 react=0 disp=0 other=0 f body kinds
  while read -r f; do
    tot=$((tot + 1))
    body=$(git -C "$REPO" show "$1:$f")
    kinds=$(printf '%s\n' "$body" | tr -d '\r' | grep -oE '^\s*(push|pull_request|schedule|workflow_dispatch|workflow_call|release)\s*:' \
            | sed 's/[^a-z_]//g' | sort -u | tr '\n' ' ')
    case $kinds in
      *push*|*schedule*|*pull_request*|*release*) react=$((react + 1)); ;;
    esac
    case $kinds in
      *workflow_dispatch*)
        case $kinds in
          *push*|*schedule*|*pull_request*|*release*) ;;
          *) disp=$((disp + 1)); ;;
        esac ;;
    esac
    [ -z "$kinds" ] && other=$((other + 1))
  done < <(git -C "$REPO" ls-tree -r --name-only "$1" -- .github/workflows | grep -v '\.disabled$')
  echo "всего=$tot запускающихся_сами=$react только_по_требованию=$disp без_триггера=$other"
}

echo "=== до удаления: дерево $BEFORE ==="
count_kinds "$BEFORE"
echo "=== после удаления: дерево $AFTER ==="
count_kinds "$AFTER"
echo "=== что осталось в $AFTER (включая .disabled) ==="
git -C "$REPO" ls-tree -r --name-only "$AFTER" -- .github/workflows
echo "=== наши файлы: триггеры целиком ==="
for f in .github/workflows/kit-build.yml .github/workflows/kit-build-cuda.yml; do
  if git -C "$REPO" cat-file -e "$AFTER:$f" 2>/dev/null; then
    printf '%s -> ' "$f"
    git -C "$REPO" show "$AFTER:$f" | tr -d '\r' | grep -E '^\s*(on:|push:|schedule:|workflow_dispatch|release:)' | head -5 | tr '\n' ' '
    echo
  else
    printf '%s -> НЕТ В ДЕРЕВЕ\n' "$f"
  fi
done
echo "=== в main форка Strata: дерево 509a2e66 ==="
E=C:/Projects/Strata-3060Ti/engine
git -C "$E" ls-tree -r --name-only 509a2e66 -- .github/workflows | while read -r f; do
  printf '%s -> ' "$f"
  git -C "$E" show "509a2e66:$f" | tr -d '\r' | grep -oE '^\s*(push|pull_request|schedule|workflow_dispatch|release)\s*:' | sed 's/[^a-z_]//g' | sort -u | tr '\n' ' '
  echo
done

after=$(count_kinds "$AFTER")
case $after in
  *запускающихся_сами=0*) echo; echo "ВЕРДИКТ: после удаления файлов, запускающихся самим пушем, нет"; exit 0 ;;
  *) echo; echo "ВЕРДИКТ: сами запускающиеся файлы остались ($after)"; exit 1 ;;
esac
