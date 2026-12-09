#!/usr/bin/env bash
# Инвентарь «точек истины» обоих движков: где лежат бинарники, на каких коммитах ветки,
# какие патчи в каждом дереве llama, где профили с tuned-параметрами.
# Только чтение; вызов: bash inventory_engines_2026-11-11.sh
set -u
R=/c/Projects/Strata-3060Ti
echo "=== 1. бинарники движков (размер, mtime) ==="
find "$R" -maxdepth 4 \( -name "strata*.exe" -o -name "llama-server*.exe" -o -name "strata-q36.exe" \) \
     -not -path "*/.git/*" -printf "%10s  %TY-%Tm-%Td %TH:%TM  %p\n" 2>/dev/null | sort -k3 -u

echo
echo "=== 2. ветка/HEAD каждого дерева llama ==="
for d in llama.cpp llama-master llama-3cf llama-pr llama-149f; do
  p="$R/$d"
  [ -d "$p/.git" ] || p="$R/$d"
  printf "%-14s %-16s %s\n" "$d" \
    "$(git -C "$R/$d" branch --show-current 2>/dev/null || echo detached)" \
    "$(git -C "$R/$d" log --oneline -1 2>/dev/null)"
done

echo
echo "=== 3. наши патч-коммиты в master-цепочке (не из апстрима) ==="
git -C "$R/llama-master" log --oneline -25 2>/dev/null | head -25

echo
echo "=== 4. что в engine main относительно апстрима ==="
git -C "$R/engine" log --oneline origin/main..HEAD 2>/dev/null | wc -l
git -C "$R/engine" log --oneline -8 2>/dev/null

echo
echo "=== 5. профили с tuned-параметрами ==="
find "$R/harness" -name "*.json" -printf "%10s  %p\n" 2>/dev/null | sort -k2 | head -40
