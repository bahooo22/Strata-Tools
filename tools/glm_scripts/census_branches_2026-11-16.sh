#!/usr/bin/env bash
# Перепись веса и нужды для списка на удаление (16.11): деревья llama-куста, worktree'ы,
# состояние push у каждой локальной ветки, ссылки живых носителей на пути деревьев.
# Только чтение; ничего не удаляет. rc=0 всегда, если замер состоялся.
ROOT='C:/Projects/Strata-3060Ti'
GLMDIR='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-16_session'
OUT="$GLMDIR/census-branches-2026-11-16.txt"
{
echo "# Перепись веток/деревьев на 16.11"
echo
echo "## worktree list engine"
git -C "$ROOT/engine" worktree list
echo
echo "## worktree list llama"
git -C "$ROOT/llama.cpp" worktree list
echo
echo "## вес деревьев (du, МиБ)"
for d in "$ROOT"/llama* "$ROOT"/dist-sync-llama "$ROOT"/harness "$ROOT"/engine/build-kit "$ROOT"/engine/build; do
  [ -e "$d" ] || continue
  sz=$(du -sxB1 "$d" 2>/dev/null | cut -f1)
  printf "%12d МиБ  %s\n" $((sz/1048576)) "$d"
done
echo
echo "## локальные ветки llama: tip, запушен ли (содержит remote), занят ли worktree"
git -C "$ROOT/llama.cpp" for-each-ref --format='%(refname:lstrip=2)' refs/heads | while read -r b; do
  tip=$(git -C "$ROOT/llama.cpp" rev-parse --short "$b")
  contained=$(git -C "$ROOT/llama.cpp" for-each-ref --format='%(refname:lstrip=3)' --contains "$b" refs/remotes 2>/dev/null | tr '\n' ' ')
  wt=$(git -C "$ROOT/llama.cpp" worktree list --porcelain | grep -B2 "branch refs/heads/$b" | grep '^worktree ' | sed 's/worktree //')
  printf "%-28s %s  в remote: [%s]  worktree: %s\n" "$b" "$tip" "${contained:-нет}" "${wt:-свободна}"
done
echo
echo "## локальные ветки engine: то же"
git -C "$ROOT/engine" for-each-ref --format='%(refname:lstrip=2)' refs/heads | while read -r b; do
  tip=$(git -C "$ROOT/engine" rev-parse --short "$b")
  contained=$(git -C "$ROOT/engine" for-each-ref --format='%(refname:lstrip=3)' --contains "$b" refs/remotes 2>/dev/null | tr '\n' ' ')
  printf "%-28s %s  в remote: [%s]\n" "$b" "$tip" "${contained:-НЕТ}"
done
echo
echo "## теги backup/* в обоих репах"
git -C "$ROOT/engine" tag -l 'backup/*' | sed 's/^/engine  /'
git -C "$ROOT/llama.cpp" tag -l 'backup/*' | sed 's/^/llama   /'
echo
echo "## на какие деревья llama ссылается живой harness (configs, scripts, README)"
for d in llama-3cf llama-kit llama-master llama-moecache llama-pr dist-sync-llama; do
  n=$(grep -rl "$d" "$ROOT/harness/config" "$ROOT/harness/scripts" "$ROOT/harness/gateway" "$ROOT/harness/kit/models.json" "$ROOT/harness/README.md" 2>/dev/null | wc -l)
  echo "  $d: файлов harness со ссылкой = $n"
  grep -rn "$d" "$ROOT/harness/config" 2>/dev/null | head -2
done
echo
echo "## ссылки на деревья в engine/packaging (CI и локальные прогоны)"
for d in llama-3cf llama-kit llama-master llama-moecache llama-pr dist-sync-llama; do
  n=$(grep -rl "$d" "$ROOT/engine/packaging" "$ROOT/engine/.github/workflows" 2>/dev/null | wc -l)
  echo "  $d: файлов packaging/workflows со ссылкой = $n"
done
echo
echo "## glm/scripts: ссылки на деревья llama (живые мерки)"
for d in llama-3cf llama-moecache llama-pr dist-sync-llama; do
  n=$(grep -rl "Strata-3060Ti[/\\\\]$d" /e/eXample/Documents/Source/Github/_work_with_llm/glm/scripts 2>/dev/null | wc -l)
  echo "  $d: скриптов со ссылкой = $n"
done
} > "$OUT" 2>&1
echo "запись: $OUT ($(wc -c < "$OUT") Б)"
cat "$OUT"
