#!/usr/bin/env bash
# Мерка #5: чем именно our-дерево отличается от апстрима и есть ли у апстрима разрыв
# «хост передаёт флаг, движок его не знает».
set -u
E="/c/Projects/Strata-3060Ti/engine"
UP="upstream/main"

echo "== A. footprint: файлы, где HEAD отличается от $UP (top 15 по строкам) =="
git -C "$E" diff --numstat HEAD "$UP" | sort -k1,1 -rn | head -15
echo "всего отличающихся файлов: $(git -C "$E" diff --name-only HEAD "$UP" | wc -l)"

echo
echo "== B. serve/server.py: строки errors= в HEAD и в $UP =="
for rev in HEAD "$UP"; do
  echo "  $rev:"
  git -C "$E" grep -n -F -e 'errors=' "$rev" -- serve/server.py | sed 's|^|    |'
done

echo
echo "== C. кто передаёт --vram-reserve-mib / --kv-type и знает ли их движок =="
for lit in '--vram-reserve-mib' '--kv-type'; do
  echo "  хост-слой $UP:"
  git -C "$E" grep -n -F -e "$lit" "$UP" -- apps src/program setup.py 2>/dev/null | head -4 | sed 's|^|    |'
  echo "  движок $UP (q36_engine.cu): $(git -C "$E" grep -c -F -e "$lit" "$UP" -- src/qwen35/q36_engine.cu 2>/dev/null | wc -l) совпадений"
  echo "  движок HEAD (q36_engine.cu):"
  git -C "$E" grep -n -F -e "$lit" HEAD -- src/qwen35/q36_engine.cu | sed 's|^|    |'
done

echo
echo "== D. как движок апстрима реагирует на незнакомый аргумент =="
git -C "$E" grep -n -E -e 'unknown (argument|option)|unrecognized|not a known flag' "$UP" -- src/qwen35/q36_engine.cu | head -8
echo "-- строки парсера args у апстрима (последняя ветка else): --"
git -C "$E" show "$UP:src/qwen35/q36_engine.cu" 2>/dev/null | grep -n 'return 2; *// unknown\|unknown arg\|unrecognized' | head -5
rc=$?
echo "rc=$rc"
