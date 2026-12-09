#!/usr/bin/env bash
# Данные для ревизии аудита апстрим-синка (план §3.1) ПОСЛЕ трёх мержей 11.11.
#
# Что снимает и зачем. Документ docs/upstream/2026-11-11-sync-audit.md описывает базы и кончики,
# снятые до сегодняшних мержей (Strata main=ac346145, llama kit-all=956591f45 влит, kit-all
# Страты=56d4e078). После мержей вершины другие, и ревизия обязана называть фактические числа
# коммитов и их разбивку, а не прежнюю. Списки коммитов печатаются от merge-base до новой вершины
# - ровно тот диапазон, который влит, поэтому «64» и «19» в тексте будут сверены, а не пересказаны.
#
# Фильтр «относится к нашему стенду» - по изменённым путям: движок (src/, serve/, include/),
# приложения (apps/), тесты (tests/), поставка (packaging/, cmake/) против чистых доков и
# инструментов. Мера печатает обе половины, чтобы корзина не была подгонкой.
#
# Коды: 0 списки сняты, 2 нет входа (дерево или ref).
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1 LC_ALL=C

R='C:/Projects/Strata-3060Ti'
G='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
OUT="$G/sync-audit-refresh.log"
: > "$OUT"

fail=0
{
  echo "### ревизия аудита синка $(date -Is)"
  for d in "$R/engine" "$R/llama-kit" "$R/engine-kit-kitall"; do
    git -C "$d" rev-parse --git-dir >/dev/null 2>&1 || { echo "ОТКАЗ: $d не git-дерево"; fail=1; }
  done
  [ "$fail" -ne 0 ] && { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ"; exit 2; }

  echo "--- вершины носителей"
  for spec in "engine:main" "engine:upstream/main" "engine:kit-all" "llama-kit:kit-all" \
              "llama-kit:origin/master" "engine-kit-kitall:kit-all" "llama-3cf:HEAD"; do
    d=${spec%%:*}; ref=${spec##*:}
    printf '  %-18s %-16s %s\n' "$d" "$ref" "$(git -C "$R/$d" rev-parse --short "$ref" 2>/dev/null || echo НЕТ)"
  done

  echo "--- грязь деревьев (должна быть 0: меры снимаются с закоммиченного дерева)"
  for d in engine llama-kit engine-kit-kitall llama-3cf; do
    printf '  %-18s %s\n' "$d" "$(git -C "$R/$d" status --porcelain | wc -l | tr -d ' ')"
  done

  echo
  echo "=== что влил каждый мерж: диапазон P1..P2 (первый родитель -> второй родитель) ==="
  # База обязана быть ПЕРВЫМ родителем (вершина своей ветки до мержа): второй родитель - это и
  # есть влитая вершина апстрима, и диапазон от него до самого себя пуст (первая проба этой меры
  # именно так и печатала «0 коммитов» там, где влито 64).
  describe_merge() {
    local dir=$1 br=$2 label=$3 p1 p2
    read -r p1 p2 _ <<< "$(git -C "$dir" log --merges -1 --format=%P "$br")"
    echo
    echo "--- $label: мерж в $dir:$br"
    echo "    P1 (своя вершина до мержа) = $(git -C "$dir" rev-parse --short "$p1")"
    echo "    P2 (влитая вершина)        = $(git -C "$dir" rev-parse --short "$p2")"
    local n=$(git -C "$dir" rev-list --count "$p1..$p2")
    local paths=$(git -C "$dir" diff --name-only "$p1" "$p2" | wc -l | tr -d ' ')
    echo "    влито коммитов: $n   путей в дельте: $paths"
    echo "    --- разбивка по верхним каталогам дельты ---"
    git -C "$dir" diff --numstat "$p1" "$p2" | awk '{print $3}' | awk -F/ '{print $1}' | sort | uniq -c | sort -rn | sed 's/^/      /'
    echo "    --- список коммитов (subject | верхние каталоги) ---"
    git -C "$dir" log --reverse --format='%h|%s' "$p1..$p2" | while IFS='|' read -r h s; do
      dirs=$(git -C "$dir" show --format= --name-only "$h" | awk -F/ 'NF>1{print $1}' | sort -u | paste -sd, -)
      [ -z "$dirs" ] && dirs=$(git -C "$dir" show --format= --name-only "$h" | head -1)
      printf '      %s | %s | %s\n' "$h" "$s" "$dirs"
    done
  }
  describe_merge "$R/engine" main "STRATA main <- upstream/main"
  describe_merge "$R/llama-kit" kit-all "LLAMA kit-all <- origin/master"
  describe_merge "$R/engine-kit-kitall" kit-all "ENGINE kit-all <- main"

  echo
  echo "=== разбивка диапазонов: свои коммиты против мержей, и что дошло после прежней пересъёмки ==="
  # Прежняя «Пересъёмка Страты» считала 49 коммитов без мержей и до tip 6c642df7; мержmain влил
  # диапазон целиком (64), поэтому в документе обязаны жить оба числа с названной базой, иначе
  # «49» и «64» выглядят противоречием.
  for spec in "engine:main" "llama-kit:kit-all" "engine-kit-kitall:kit-all"; do
    d=${spec%%:*}; br=${spec##*:}
    read -r p1 p2 _ <<< "$(git -C "$R/$d" log --merges -1 --format=%P "$br")"
    printf '  %-18s %-9s всего %s | без мержей %s | мержей %s\n' "$d" "$br" \
      "$(git -C "$R/$d" rev-list --count "$p1..$p2")" \
      "$(git -C "$R/$d" rev-list --count --no-merges "$p1..$p2")" \
      "$(git -C "$R/$d" rev-list --count --merges "$p1..$p2")"
  done
  echo "  --- Strata: что дошло в upstream после 6c642df7 (прежний tip пересъёмки 17:51)"
  git -C "$R/engine" log --format='      %h | %s' 6c642df7..c1ff07f1 2>&1 | sed 's/^/  /' || echo "    нет ref 6c642df7"
  echo "  --- число таких коммитов: $(git -C "$R/engine" rev-list --count 6c642df7..c1ff07f1 2>/dev/null || echo НЕТ)"

  echo
  echo "=== покрытия после мержей (cherry, только не покрытые) ==="
  for spec in "engine:kit-all:main" "engine:main:upstream/main" "llama-kit:kit-all:origin/master"; do
    d=${spec%%:*}; rest=${spec#*:}; t=${rest%%:*}; b=${rest##*:}
    printf '  %-12s cherry %s %s -> не покрыто %s\n' "$d" "$t" "$b" \
      "$(git -C "$R/$d" cherry "$t" "$b" | grep -c '^+')"
  done
} >> "$OUT" 2>&1
rc=$?
echo "  съёмка rc=$rc  лог=$OUT"
wc -l "$OUT" | sed 's/^/  строк лога: /'
exit $rc
