#!/usr/bin/env bash
# Финал: сверка удалённого состояния после пуша + инвентарь локальных веток Страты (что уникально против main).
set -u
E="/c/Projects/Strata-3060Ti/engine"
L="/c/Projects/Strata-3060Ti/llama.cpp"

git -C "$E" fetch --prune origin >/dev/null 2>&1
rc1=$?
git -C "$L" fetch --prune fork >/dev/null 2>&1
rc2=$?
echo "  rc(fetch engine)=$rc1   rc(fetch llama fork)=$rc2"
echo
echo "##### Страта #####"
echo "  local main     : $(git -C "$E" rev-parse --short main)"
echo "  origin/main    : $(git -C "$E" rev-parse --short origin/main)"
echo "  расход (у них/у нас): $(git -C "$E" rev-list --left-right --count origin/main...main | tr '\t' ' ')"
echo "  наши патчи на GitHub? tip main == origin/main: $([ "$(git -C "$E" rev-parse main)" = "$(git -C "$E" rev-parse origin/main)" ] && echo ДА || echo НЕТ)"
echo "  локальные ветки, чей контент НЕ в main (уникальные коммиты по patch-id):"
for b in $(git -C "$E" for-each-ref --format='%(refname:short)' refs/heads); do
  [ "$b" = "main" ] && continue
  cnt=$(git -C "$E" rev-list --count main.."$b" 2>/dev/null)
  echo "      $b : позже main на $cnt"
done

echo
echo "##### llama.cpp #####"
for b in kit-all-sync bench-3060ti; do
  echo "  $b : local=$(git -C "$L" rev-parse --short "$b")  fork=$(git -C "$L" rev-parse --short "fork/$b" 2>/dev/null || echo НЕТ)"
done
echo "  расход kit-all-sync с форком: $(git -C "$L" rev-list --left-right --count fork/kit-all-sync...kit-all-sync 2>/dev/null | tr '\t' ' ')"
echo "  расход bench-3060ti с форком: $(git -C "$L" rev-list --left-right --count fork/bench-3060ti...bench-3060ti 2>/dev/null | tr '\t' ' ')"
echo "  fork/h2d-hooks-head ушёл вперёд локальной на: $(git -C "$L" rev-list --count h2d-hooks-head..fork/h2d-hooks-head 2>/dev/null)"

echo
echo "##### harness #####"
H="/c/Projects/Strata-3060Ti/harness"
echo "  remote: $(git -C "$H" remote | tr '\n' ' ')"
echo "  main: $(git -C "$H" rev-parse --short main)  dirty: $(git -C "$H" status --porcelain | wc -l)"
