#!/usr/bin/env bash
# Наша серия коммитов поверх общего предка с Niko1221/Strata (merge_base c6f6427d9).
# Только чтение git; ничего не изменяем.
set -u
MB=c6f6427d9de9016fd92d13e29740f65625261df7
for D in "/c/Projects/Strata-3060Ti/engine" "/e/eXample/Documents/Source/Github/_work_with_llm/../../Strata-3060Ti/engine"; do
  [ -d "$D/.git" ] || [ -e "$D/.git" ] || { echo "SKIP(no git): $D"; continue; }
  echo "=== tree: $D"
  git -C "$D" merge-base --is-ancestor "$MB" HEAD 2>/dev/null && echo "merge_base is ancestor: yes" || echo "merge_base is ancestor: NO (wrong base)"
  echo "count since merge_base: $(git -C "$D" rev-list --count "$MB"..HEAD)"
  echo "--- by title prefix"
  git -C "$D" log --format='%s' "$MB"..HEAD | sed -n 's/^\(\[[^]]*\]\|[A-Za-z_][A-Za-z0-9_]*[(!:]\{0,1\}[^ :]*\).*/\1/p' | tr -d '()' | sort | uniq -c | sort -rn | head -25
  echo "--- last 30 subjects"
  git -C "$D" log --format='%h %ad %s' --date=short -30 "$MB"..HEAD
done
