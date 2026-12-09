#!/usr/bin/env bash
# Детали цепочки #322: связь kit-all и kit-all-sync, страховки, чем мерялись тесты,
# что говорят два документа про синк llama, и где скрипты упаковки/слияния замеров. Только чтение.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
L='C:/Projects/Strata-3060Ti/llama-kit'
E='C:/Projects/Strata-3060Ti/engine'
D='C:/Projects/Strata-3060Ti/docs'
S='E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts'
G='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'

echo "=== все страховки kit-all (ветки и теги) ==="
git -C "$L" for-each-ref --format='%(refname) %(objectname:short)' | grep -i "kit" | head -12

echo
echo "=== kit-all против kit-all-sync ==="
echo "  kit-all:      $(git -C "$L" rev-parse --short kit-all)  $(git -C "$L" log -1 --format=%s kit-all)"
echo "  kit-all-sync: $(git -C "$L" rev-parse --short kit-all-sync)  $(git -C "$L" log -1 --format=%s kit-all-sync)"
echo "  общая база:   $(git -C "$L" merge-base kit-all kit-all-sync | cut -c1-9)"
echo "  в kit-all-sync чего нет в kit-all: $(git -C "$L" rev-list --count kit-all..kit-all-sync)"
echo "  в kit-all чего нет в kit-all-sync: $(git -C "$L" rev-list --count kit-all-sync..kit-all)"
echo "  база относительно origin/master: позади $(git -C "$L" rev-list --count kit-all-sync..origin/master), впереди $(git -C "$L" rev-list --count origin/master..kit-all-sync)"

echo
echo "=== наши коммиты в kit-all-sync (против origin/master) ==="
git -C "$L" log --oneline origin/master..kit-all-sync | sed 's/^/  /'

echo
echo "=== чем мерили тесты: хвост лога сборки+тестов синка ==="
tail -12 "$G/build-kit-llama-sync-2026-11-11.log" 2>/dev/null | sed 's/^/  /'
echo "--- лог тестов комплекта ---"
tail -12 "$G/build-kit-all-tests.log" 2>/dev/null | sed 's/^/  /'

echo
echo "=== доступные тесты в build-kit ==="
ls "$L/build-kit/bin" 2>/dev/null | grep -i "test" | head -20 | sed 's/^/  /'
echo "  ctestlist:"
(cd "$L/build-kit" && ctest -N 2>/dev/null | tail -6) | sed 's/^/  /'

echo
echo "=== гейт покрытия kit-all по patch-id (#321) ==="
head -20 "$G/coverage-kitall-2026-11-11.txt" 2>/dev/null | sed 's/^/  /'

echo
echo "=== что сейчас написано в sync-audit про llama ==="
for f in "$D/upstream/2026-11-11-sync-audit.md" "$D/upstream/2026-11-11-sync-audit.en.md"; do
  echo "  --- $(basename "$f") ($(wc -l < "$f") строк) ---"
  grep -n "синк\|Синк\|sync\|3d94ffe\|46 \|17701e4\|не выполнялся\|не выполнялось" "$f" | head -12 | sed 's/^/    /'
done

echo
echo "=== скрипты упаковки и слияния замеров ==="
ls -1 "$S" | grep -i "pack_kit\|merge_kit" | sed 's/^/  /'
echo "--- первые строки merge_kit_measures ---"
head -14 "$S/merge_kit_measures_2026-11-11.py" 2>/dev/null | sed 's/^/  /'
echo "--- где pack_kit.ps1 ---"
find "$E" -maxdepth 3 -name "pack_kit.ps1" -printf '  %p  %TY-%Tm-%Td %TH:%TM\n' 2>/dev/null | head
