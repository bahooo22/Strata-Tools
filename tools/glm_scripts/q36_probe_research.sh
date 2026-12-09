#!/bin/bash
# Разведка окружения для research-пункта [3]: где лежит движок Strata, какой удалённый репозиторий,
# какие HEAD/SHA пинить в первичниках. Только чтение, ничего не меняет.
# Вывод: E:/tmp/q36_probe.txt, rc: E:/tmp/q36_probe_rc.txt
O=E:/tmp/q36_probe.txt
R=E:/tmp/q36_probe_rc.txt
: > "$O"

probe_repo() {
  local d="$1"
  echo "=== $d" >> "$O"
  if [ -d "$d" ]; then
    git -C "$d" rev-parse --short HEAD 2>&1 | sed 's/^/HEAD_short=/' >> "$O"
    git -C "$d" rev-parse HEAD 2>&1 | sed 's/^/HEAD_full=/' >> "$O"
    git -C "$d" log -1 --date=iso-strict --format='HEAD_date=%ad%nHEAD_subject=%s' 2>&1 >> "$O"
    git -C "$d" remote -v 2>&1 | sed 's/^/remote=/' >> "$O"
    git -C "$d" branch --show-current 2>&1 | sed 's/^/branch=/' >> "$O"
  else
    echo "MISSING_DIR" >> "$O"
  fi
}

echo "=== содержимое E:/eXample/Documents/Source/Github (только каталоги)" >> "$O"
ls -1 "E:/eXample/Documents/Source/Github" 2>&1 | sed 's/^/  /' >> "$O"
echo "=== содержимое E:/eXample/Documents/Source/Github/Fork" >> "$O"
ls -1 "E:/eXample/Documents/Source/Github/Fork" 2>&1 | sed 's/^/  /' >> "$O"

probe_repo "E:/eXample/Documents/Source/Github/Strata-3060Ti"
probe_repo "E:/eXample/Documents/Source/Github/_work_with_llm"
for d in E:/eXample/Documents/Source/Github/*/; do
  n=$(basename "$d")
  if [ -f "$d/.git/config" ] && [ -f "$d/engine/src/qwen35/q36_engine.cu" ]; then
    echo "ENGINE_CANDIDATE=$d" >> "$O"
    probe_repo "$d"
  fi
done

echo "=== где вообще лежит q36_engine.cu (глубина 4)" >> "$O"
find "E:/eXample/Documents/Source/Github" -maxdepth 4 -name q36_engine.cu 2>/dev/null | sed 's/^/  /' >> "$O"
echo "=== worktree E:/tmp/fa-q40" >> "$O"
git -C E:/tmp/fa-q40 rev-parse --short HEAD 2>&1 | sed 's/^/fa-q40_HEAD=/' >> "$O"
git -C E:/tmp/fa-q40 status --porcelain 2>&1 | sed 's/^/  /' >> "$O"
echo done > "$R"
