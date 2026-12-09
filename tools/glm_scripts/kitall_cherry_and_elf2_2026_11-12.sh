#!/usr/bin/env bash
# G5. patch-id: какие из 10 коммитов kit-all реально отсутствуют в main (git cherry).
# G6. содержательная проверка по коду main: маркеры каждого отсутствующего фикс-коммита.
# G7. кубины прежнего и нового носителя - с правильным разбором cuobjdump.
set -u
R="C:/Projects/Strata-3060Ti"
CUOBJ="/c/Program Files/NVIDIA GPU Computing Toolkit/CUDA/v13.3/bin/cuobjdump.exe"
OLD="$R/dist/gpu-infer-kit/bin/strata-q36.exe"
NEW="$R/dist/stage/gpu-infer-kit/bin/strata-q36.exe"

echo "== G5. git cherry: '-' = патч уже в main по patch-id, '+' = нет =="
git -C "$R/engine" cherry -v HEAD 0f37b86e | sed 's/^/  /'

echo
echo "== G6. маркеры фиксов в рабочем дереве main (HEAD) =="
cd "$R/engine" || exit 1
for pat in 'xsuper' 'need %.1f MiB' 'Q4_K' 'q4_k_down' 'kv_q' 'fmt 12'; do
  c=$(git grep -I -c -F "$pat" HEAD -- src 2>/dev/null | awk -F: '{s+=$3} END{print s+0}')
  echo "  [$pat] влёт src: hits=$c"
done
echo "-- чем именно различаются q36_engine.cu / gemm.cu / generate.cpp (main vs kit-all)"
git diff --no-color HEAD 0f37b86e -- src/qwen35/q36_engine.cu src/prefill/gemm.cu src/program/generate.cpp | head -70

echo
echo "== G7. кубины: разбор =="
for tag in OLD NEW; do
  f=$( [ "$tag" = OLD ] && echo "$OLD" || echo "$NEW" )
  if [ ! -f "$f" ]; then echo "  $tag: файла нет"; continue; fi
  "$CUOBJ" --list-elf "$f" > "/tmp/le-$tag.txt" 2>/tmp/le-$tag.err
  echo "  $tag: rc=$? строк=$(wc -l < /tmp/le-$tag.txt) err=$(wc -l < /tmp/le-$tag.err)"
done
echo "-- первые 6 строк вывода (шаблон разбора):"
head -6 /tmp/le-NEW.txt | sed 's/^/  /'
echo "-- имена функций, извлечённые обеими попытками:"
for tag in OLD NEW; do
  grep -aoiE 'Function[[:space:]]*:[[:space:]]*[^[:space:]]+' "/tmp/le-$tag.txt" | sed -E 's/.*:[[:space:]]*//' | sort -u > "/tmp/fn-$tag.txt"
  echo "  $tag: $(wc -l < /tmp/fn-$tag.txt) уникальных"
done
if [ -s /tmp/fn-OLD.txt ] && [ -s /tmp/fn-NEW.txt ]; then
  echo "-- только в прежнем: $(comm -23 /tmp/fn-OLD.txt /tmp/fn-NEW.txt | wc -l)"
  comm -23 /tmp/fn-OLD.txt /tmp/fn-NEW.txt | head -15 | sed 's/^/     /'
  echo "-- только в новом: $(comm -13 /tmp/fn-OLD.txt /tmp/fn-NEW.txt | wc -l)"
  comm -13 /tmp/fn-OLD.txt /tmp/fn-NEW.txt | head -15 | sed 's/^/     /'
fi
