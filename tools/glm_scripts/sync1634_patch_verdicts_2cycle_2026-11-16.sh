#!/usr/bin/env bash
# sync1634_patch_verdicts_2cycle_2026-11-16.sh — шаг 1.5 плана вторым циклом: «нужен ли патч ещё»
# против свежих head (engine 74da7cf82, kit-all-sync c5645b4a6, master 42d80425a).
# Носители штатные, ничего нового не измеряем — только переснимаем на новой базе.
# Коды: 0 — обе меры состоялись; 2 — префлайт/носитель не состоялись (не путать с «не покрыто»).
set -u
E=/c/Projects/Strata-3060Ti/engine
LK=/c/Projects/Strata-3060Ti/llama-kit
LM="/e/eXample/Documents/Source/Github/Strata-3060Ti/llama-master"
SCR=/e/eXample/Documents/Source/Github/_work_with_llm/glm/scripts
SES=/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-16_session
rc=0

echo '=== префлайт: кончики второго цикла на месте, деревья чисты ==='
FAIL=0
[ "$(git -C $E rev-parse --short HEAD)" = "74da7cf82" ] || { echo "ОТКАЗ: engine HEAD $(git -C $E rev-parse --short HEAD) != 74da7cf82"; FAIL=2; }
[ "$(git -C $LK rev-parse --short HEAD)" = "c5645b4a6" ] || { echo "ОТКАЗ: llama-kit HEAD $(git -C $LK rev-parse --short HEAD) != c5645b4a6"; FAIL=2; }
[ "$(git -C "$LM" rev-parse --short HEAD)" = "42d80425a" ] || { echo "ОТКАЗ: llama-master HEAD $(git -C "$LM" rev-parse --short HEAD) != 42d80425a"; FAIL=2; }
for d in "$E" "$LK" "$LM"; do
  n=$(git -C "$d" status --porcelain | wc -l)
  [ "$n" -eq 0 ] || { echo "ОТКАЗ: $d грязно ($n записей)"; FAIL=2; }
done
[ $FAIL -eq 0 ] || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: ничего не тронуто"; exit 2; }
echo "префлайт зелёный: 3 кончика второго цикла, деревья чисты"

echo
echo '=== A. покрытие go-наборов по patch-id (coverage_kitall_patchid) ==='
python -X utf8 "$SCR/coverage_kitall_patchid_2026-11-11.py" > "$SES/sync1634-coverage.out" 2>&1
rcA=$?
echo "rc=$rcA"
tail -15 "$SES/sync1634-coverage.out"

echo
echo '=== B. живость наших рычагов на новой базе (our_patches_still_apply) ==='
python -X utf8 "$SCR/our_patches_still_apply_2026_11-12.py" --since 2026-11-09 > "$SES/sync1634-stillapply.out" 2>&1
rcB=$?
echo "rc=$rcB"
tail -20 "$SES/sync1634-stillapply.out"

echo
echo '=== C. реверт #26014 на свежем head апстрима (зонд по коду, не по статусу PR) ==='
if git -C $LK cat-file -e origin/master:tests/test-llama-mmap.cpp 2>/dev/null; then
  echo "тест unbuffered load в head апстрима ЕСТЬ => реверт 0e6d62315 нужен и дальше"
else
  echo "теста в head апстрима НЕТ => проверять, ушёл ли сам код unbuffered load, прежде чем снимать реверт"
fi
echo "наш staged/закоммиченный blob llama-mmap.cpp: $(git -C $LK rev-parse --short 'HEAD:src/llama-mmap.cpp')"
echo "blob реверта 0e6d62315:                        $(git -C $LK rev-parse --short '0e6d62315:src/llama-mmap.cpp')"

echo
echo '=== ВЕРДИКТ ==='
if [ $rcA -eq 2 ] || [ $rcB -eq 2 ]; then echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: носитель вернул 2"; exit 2; fi
[ $rcA -eq 0 ] && [ $rcB -eq 0 ] && { echo "ОБЕ МЕРЫ СОСТОЯЛИСЬ ЗЕЛЁНЫМИ"; exit 0; }
echo "МЕРЫ СОСТОЯЛИСЬ, ЕСТЬ ЗАМЕЧАНИЯ (rcA=$rcA rcB=$rcB) — читать хвосты выше"
exit 0
