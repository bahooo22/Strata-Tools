#!/usr/bin/env bash
# G. kit-all вне main: коммиты, файлы, и главный тест - чем реально отличаются кубины
#    прежнего носителя (dist/gpu-infer-kit, собран из engine-kit-kitall@0f37b86e)
#    от нового (dist/stage/gpu-infer-kit, собран из engine@main 37d34a9a).
set -u
R="C:/Projects/Strata-3060Ti"
CUOBJ="/c/Program Files/NVIDIA GPU Computing Toolkit/CUDA/v13.3/bin/cuobjdump.exe"
OLD="$R/dist/gpu-infer-kit/bin/strata-q36.exe"
NEW="$R/dist/stage/gpu-infer-kit/bin/strata-q36.exe"

echo "== G1. коммиты kit-all (0f37b86e), которых нет в HEAD=main =="
n=$(git -C "$R/engine" rev-list --count HEAD..0f37b86e)
echo "  count=$n"
git -C "$R/engine" log --oneline HEAD..0f37b86e | head -30
echo "-- обратное направление (main сверх kit-all)"
echo "  count=$(git -C "$R/engine" rev-list --count 0f37b86e..HEAD)"

echo
echo "== G2. файлы, различающиеся между main и kit-all =="
git -C "$R/engine" diff --stat HEAD 0f37b86e | tail -25

echo
echo "== G3. набор CUDA-функций: прежний носитель против нового =="
for tag in OLD NEW; do
  f=$( [ "$tag" = OLD ] && echo "$OLD" || echo "$NEW" )
  if [ ! -f "$f" ]; then echo "  $tag: файла нет ($f)"; continue; fi
  "$CUOBJ" --list-elf "$f" 2>/dev/null | grep -aoE 'Function : [^ ]+' | sed 's/Function : //' | sort -u > "/tmp/elf-$tag.txt"
  echo "  $tag: $(wc -l < /tmp/elf-$tag.txt) уникальных функций, файл $(stat -c %s "$f") Б"
done
if [ -s /tmp/elf-OLD.txt ] && [ -s /tmp/elf-NEW.txt ]; then
  echo "-- только в прежнем (kit-all):"
  comm -23 /tmp/elf-OLD.txt /tmp/elf-NEW.txt | head -40
  echo "  итого: $(comm -23 /tmp/elf-OLD.txt /tmp/elf-NEW.txt | wc -l)"
  echo "-- только в новом (main):"
  comm -13 /tmp/elf-OLD.txt /tmp/elf-NEW.txt | head -40
  echo "  итого: $(comm -13 /tmp/elf-OLD.txt /tmp/elf-NEW.txt | wc -l)"
fi

echo
echo "== G4. текстовые маркеры патчей в обоих exe =="
for m in 'STRATA_Q36_SUPER_CHUNK' 'STRATA_Q36_FA_LAYER' 'super_chunk' 'q36_fa' 'need %.1f MiB, free %.1f MiB'; do
  o=$(grep -a -c -F "$m" "$OLD" 2>/dev/null); rc1=$?
  v=$(grep -a -c -F "$m" "$NEW" 2>/dev/null); rc2=$?
  echo "  [$m] прежний=${o:-0}(rc=$rc1) новый=${v:-0}(rc=$rc2)"
done
