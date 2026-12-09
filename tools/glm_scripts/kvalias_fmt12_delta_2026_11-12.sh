#!/usr/bin/env bash
# N1. kv-алиас: настоящие идентификаторы из коммита 9ecacd60.
# N2. fmt 12: чем наша инстанциация отличается от апстримовской (метрика должна различать).
# N3. дельта bench-3060ti по ВСЕМ путям (прежняя мера резала packaging/kit и давала ложный ноль).
set -u
R="C:/Projects/Strata-3060Ti"

echo "== N1. коммит kv-алиаса =="
git -C "$R/engine" show --format='%h %ad %s' --date=short --stat 9ecacd60 2>/dev/null | head -12 | sed 's/^/  /'
echo "-- идентификаторы из его diff:"
git -C "$R/engine" show --format= 9ecacd60 2>/dev/null | grep -E '^\+' \
  | grep -oiE '\b[a-z_]*alias[a-z_]*\b|\bKV_[A-Z_]+|\b[kv][A-Za-z_]*alias[A-Za-z_]*\b' | sort | uniq -c | sort -rn | head -10 | sed 's/^/  /'
echo "-- поиск по слову alias в main:"
git -C "$R/engine" grep -h -o -E '\b[A-Za-z_]*[Aa]lias[A-Za-z_]*\b' refs/heads/main -- src include | sort | uniq -c | sort -rn | head -12 | sed 's/^/  /'

echo
echo "== N2. STRATA_D_FMTS у апстрима и у нас (полные строки) =="
echo "-- main:"
git -C "$R/engine" grep -h -F 'define STRATA_D_FMTS' refs/heads/main -- src | sed 's/^/   /' | head -4
echo "-- upstream/main:"
git -C "$R/engine" grep -h -F 'define STRATA_D_FMTS' upstream/main -- src | sed 's/^/   /' | head -4
echo "-- есть ли у апстрима вообще X(12) в D_FMTS: $(git -C "$R/engine" grep -c -F 'STRATA_D_FMTS' upstream/main -- src 2>/dev/null | awk -F: '{s+=$3} END{print s+0}') вхождений макроса"

echo
echo "== N3. дельта по всем путям (три пары) =="
for pair in "engine:refs/heads/main:upstream/main" "llama-kit:refs/heads/kit-all-sync:origin/master" "llama.cpp:refs/heads/bench-3060ti:origin/master"; do
  IFS=':' read -r repo ours up <<< "$pair"
  d="$R/$repo"
  [ -d "$d" ] || { echo "  $repo: нет репы"; continue; }
  n=$(git -C "$d" diff --numstat "$up...$ours" | wc -l)
  a=$(git -C "$d" diff --numstat "$up...$ours" | awk -F'\t' '{if ($1!="-") s+=$1} END{print s+0}')
  r=$(git -C "$d" diff --numstat "$up...$ours" | awk -F'\t' '{if ($2!="-") s+=$2} END{print s+0}')
  echo "  $repo $ours vs $up: файлов $n, +$a/-$r"
  git -C "$d" diff --numstat "$up...$ours" | awk -F'\t' '{print $3}' | sed 's#^#     #' | head -12
done
