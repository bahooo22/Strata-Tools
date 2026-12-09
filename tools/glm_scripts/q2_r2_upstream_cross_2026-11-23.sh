#!/bin/bash
# R2 (аудит Q2): пересечение коммитов апстрима 0.2.20 про sm_86 / 8 ГБ / WDDM с нашим деревом.
# Режимы: --selftest (дерево, кандидаты, разрешение объектов), --discover (поиск по логам апстрима),
# --scan (мерка по кандидатам: добавленные env-символы против HEAD + доходит ли путь до qwen35).
# Только чтение: git log/show/grep/cat-file, никаких записей в дерево.
set -u

REPO="C:/Projects/Strata-3060Ti/engine"
UPSTREAM_TIP="923e2df4d"
CANDIDATES="a727ce5d1 d28c053e6 53f59c064 44710df59 307ccd1ba 0227e8517"
KEYWORDS="sm_86|8 GB|8GB|WDDM|low-vram|low vram|paging|prefill tile|reserve split"

MODE="${1:---scan}"

cd "$REPO" || { echo "ПРЕФИЛАЙТ: нет дерева $REPO (причина: cd)"; exit 3; }

echo "===== префлайт: состояние дерева ====="
echo "ветка: $(git rev-parse --abbrev-ref HEAD)"
echo "HEAD : $(git log -1 --format='%h %s')"
echo "tip 0.2.20 разрешим: $(git cat-file -e "${UPSTREAM_TIP}^{commit}" 2>/dev/null && echo да || echo НЕТ)"
echo "мерж-коммит 0.2.20 у нас: $(git log --format='%h %s' -1 49d70d327 2>/dev/null || echo НЕ найден)"
echo "вне-дерева правок: $(git status -s | wc -l)"
git status -s | head -5

echo
echo "===== layout: где лежат источники ====="
git ls-tree --name-only HEAD | head -20
echo "путь qwen35 в HEAD: $(git ls-tree --name-only HEAD engine/src/qwen35/ 2>/dev/null | head -3 | tr '\n' ' ')"

if [ "$MODE" = "--selftest" ]; then
  echo
  echo "===== selftest: разрешимость кандидатов ====="
  bad=0
  for c in $CANDIDATES; do
    if git cat-file -e "${c}^{commit}" 2>/dev/null; then
      in_up=$(git merge-base --is-ancestor "$c" "$UPSTREAM_TIP" 2>/dev/null && echo "в 0.2.20" || echo "НЕ в 0.2.20")
      in_us=$(git merge-base --is-ancestor "$c" HEAD 2>/dev/null && echo "в нашей истории" || echo "не в нашей истории")
      echo "$c  разрешим  [$in_up / $in_us]  $(git log -1 --format='%s' "$c" | cut -c1-90)"
    else
      echo "$c  НЕ РАЗРЕШИМ (объект не скачан или хеш неверен)"
      bad=$((bad + 1))
    fi
  done
  echo "итог selftest: неразрешимых $bad из $(echo $CANDIDATES | wc -w)"
  exit 0
fi

if [ "$MODE" = "--discover" ]; then
  echo
  echo "===== discover: keyword-_hits в логах апстрима до tip 0.2.20 ====="
  git log --oneline --no-merges -i --grep="$KEYWORDS" "$UPSTREAM_TIP" | head -60
  echo "--- всего хитов: $(git log --oneline --no-merges -i --grep="$KEYWORDS" "$UPSTREAM_TIP" | wc -l)"
  echo
  echo "===== какие из них уже наши предки ====="
  git log --oneline --no-merges -i --grep="$KEYWORDS" "$UPSTREAM_TIP" | awk '{print $1}' | while read -r h; do
    git merge-base --is-ancestor "$h" HEAD 2>/dev/null && echo "$h достижим из HEAD" || echo "$h НЕ достижим из HEAD"
  done | sort | uniq -c | head
  exit 0
fi

echo
echo "===== scan: по каждому кандидату ====="
for c in $CANDIDATES; do
  echo "----------------------------------------------------------------"
  if ! git cat-file -e "${c}^{commit}" 2>/dev/null; then
    echo "$c — НЕ РАЗРЕШИМ: объект не скачан или хеш неверен (переставить мерку после fetch)"
    continue
  fi
  echo "$c  $(git log -1 --format='%ad  %s' --date=short "$c")"
  echo "предок HEAD: $(git merge-base --is-ancestor "$c" HEAD && echo да || echo нет)"
  paths=$(git show --format= --name-only --diff-filter=ACMR "$c")
  echo "затронутых путей: $(echo "$paths" | grep -c . )"
  echo "$paths" | sed 's/^/    /' | head -12
  echo "доходит ли до qwen35: $(echo "$paths" | grep -c 'qwen35')"
  echo "доходит ли до engine/: $(echo "$paths" | grep -c '^engine/')"
  # какие пути кандидата отсутствуют у нас в HEAD (значит, слой не переносился)
  missing=0; present=0
  for p in $paths; do
    if git cat-file -e "HEAD:$p" 2>/dev/null; then present=$((present + 1)); else missing=$((missing + 1)); fi
  done
  echo "в HEAD есть $present путей, нет $missing"
  # добавленные env-символы кандидата против нашего HEAD
  adds=$(git show --format= -U0 "$c" | grep -E '^\+' | grep -oE 'STRATA_[A-Z0-9_]+' | sort -u)
  if [ -z "$adds" ]; then echo "новых STRATA_-env не добавлено"; else
    echo "добавленные env и их наличие у нас:"
    for t in $adds; do
      n=$(git grep -F -c "$t" HEAD -- 2>/dev/null | awk -F: '{s += $NF} END {print s + 0}')
      f=$(git grep -l -F "$t" HEAD 2>/dev/null | sed 's/^HEAD://' | head -2 | tr '\n' ',' | sed 's/,$//')
      echo "    $t : $n совпадений  ${f:-ни в одном файле}"
    done
  fi
done

echo
echo "===== итог: сколько env-маркеров кандидатов отсутствует у нас ====="
for c in $CANDIDATES; do
  git cat-file -e "${c}^{commit}" 2>/dev/null || { echo "$c неразрешим"; continue; }
  adds=$(git show --format= -U0 "$c" | grep -E '^\+' | grep -oE 'STRATA_[A-Z0-9_]+' | sort -u)
  tot=0; zero=0
  for t in $adds; do
    tot=$((tot + 1))
    n=$(git grep -F -c "$t" HEAD -- 2>/dev/null | awk -F: '{s += $NF} END {print s + 0}')
    [ "$n" = "0" ] && zero=$((zero + 1))
  done
  echo "$c: env-маркеров $tot, из них отсутствует у нас $zero"
done
