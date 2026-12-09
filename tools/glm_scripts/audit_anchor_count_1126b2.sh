#!/usr/bin/env bash
# Сверка числа якорей t(' в app-store.ts: не является ли цифра артефактом подстроки
# (emit(', get(', commit(' тоже содержат "t(').
set -u
REPO="E:/eXample/Documents/Source/Github/Fork/github_desktop_bahooo"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session"
LOG="$S/measure_final_series_1126b2tip6.txt"
cd "$REPO" || exit 3
Q=$(printf '\047')
F=app/src/lib/stores/app-store.ts

{
  echo "### сверка якорей app-store.ts $(date -Iseconds) ###"
  sub=$(grep -o "t(${Q}" "$F" | wc -l)
  word=$(grep -oE "[^A-Za-z0-9_]t\(${Q}" "$F" | wc -l)
  lines=$(grep -cE "(=|\(|,| return) *t\(${Q}" "$F")
  up=$(git show e58953b6e8:"$F" | grep -o "t(${Q}" | wc -l)
  upword=$(git show e58953b6e8:"$F" | grep -oE "[^A-Za-z0-9_]t\(${Q}" | wc -l)
  added=$(git diff e58953b6e8 HEAD -- "$F" | grep "^+" | grep -oE "[^A-Za-z0-9_]t\(${Q}" | wc -l)
  echo "подстрочная мерка t(: $sub"
  echo "мерка с границей слова: $word"
  echo "строк с вызовом: $lines"
  echo "в апстримной базе подстрочно: $up, с границей слова: $upword"
  echo "наш дифф против апстрима добавляет якорей (граница слова): $added"
  echo '--- те же три мерки по checkout.ts и clone.ts ---'
  for g in app/src/lib/git/checkout.ts app/src/lib/git/clone.ts; do
    a=$(grep -o "t(${Q}" "$g" | wc -l)
    b=$(grep -oE "[^A-Za-z0-9_]t\(${Q}" "$g" | wc -l)
    echo "$g: подстрочно $a, с границей слова $b"
  done
  echo '--- мерка сканера: каким паттерном он считает ---'
  grep -n "t(" "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/fork_merge_anchor_scan_2026-11-22.py" | grep -i "pattern\|re\.\|anchor" | head -6
} >> "$LOG" 2>&1
tail -22 "$LOG"
