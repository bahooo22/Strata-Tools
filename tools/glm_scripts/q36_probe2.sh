#!/bin/bash
# Разведка 2: где основной репозиторий движка, его remote и пинные SHA. Только чтение.
O=E:/tmp/q36_probe2.txt
R=E:/tmp/q36_probe2_rc.txt
: > "$O"

echo "=== worktree E:/tmp/fa-q40" >> "$O"
git -C E:/tmp/fa-q40 rev-parse --git-common-dir 2>&1 | sed 's/^/common_dir=/' >> "$O"
git -C E:/tmp/fa-q40 rev-parse --show-toplevel 2>&1 | sed 's/^/toplevel=/' >> "$O"
git -C E:/tmp/fa-q40 config --get remote.origin.url 2>&1 | sed 's/^/origin=/' >> "$O"
git -C E:/tmp/fa-q40 worktree list 2>&1 | sed 's/^/  /' >> "$O"
git -C E:/tmp/fa-q40 branch -a 2>&1 | sed 's/^/  /' >> "$O"

echo "=== Strata-3060Ti как объект файловой системы (junction?) " >> "$O"
ls -la "E:/eXample/Documents/Source/Github/" 2>&1 | grep -i strata | sed 's/^/  /' >> "$O"
echo "--- engine:" >> "$O"
ls -1 "E:/eXample/Documents/Source/Github/Strata-3060Ti" 2>&1 | sed 's/^/  /' >> "$O"
echo "--- engine/src/qwen35:" >> "$O"
ls -la "E:/eXample/Documents/Source/Github/Strata-3060Ti/engine/src/qwen35" 2>&1 | head -30 | sed 's/^/  /' >> "$O"

echo "=== remote-ы и HEAD по всем git-деревьям на E:/eXample/Documents/Source/Github (глубина 3)" >> "$O"
find "E:/eXample/Documents/Source/Github" -maxdepth 3 -name config -path "*/.git/*" 2>/dev/null | sed 's/^/  /' >> "$O"

echo "=== llama.cpp-форк: ищем common-dir и HEAD" >> "$O"
for d in "E:/eXample/Documents/Source/Github/Fork/gpu-unlock" "E:/eXample/Documents/Source/Github/Fork/Strata-data"; do
  echo "--- $d" >> "$O"
  git -C "$d" rev-parse --short HEAD 2>&1 | sed 's/^/  HEAD=/' >> "$O"
  git -C "$d" config --get remote.origin.url 2>&1 | sed 's/^/  origin=/' >> "$O"
done

echo "=== последние коммиты в базе движка (для пинны SHA в первичниках)" >> "$O"
git -C E:/tmp/fa-q40 log -5 --date=iso-strict --format='%h %ad %s' 2>&1 | sed 's/^/  /' >> "$O"
echo done > "$R"
