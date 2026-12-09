#!/bin/bash
# Сверка того, что принесла помощница: (1) число тестов в harness README, (2) применимость
# патча heretic down Q4_K в engine, (3) размеры её артефактов. Только чтение.
set -u
H="C:/Projects/Strata-3060Ti/harness"
E="C:/Projects/Strata-3060Ti/engine"
ART="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"

echo "== (1) число тестов в harness README (RU/EN) и чистота против HEAD"
grep -nE "Тесты \(|Tests \(" "$H/README.md" "$H/README_en.md" | cut -c1-160
echo "-- git status --porcelain по harness"
git -C "$H" status --porcelain | head -10
echo "rc=$?"
echo "-- когда в README_en.md появилось 32 (по содержимому)"
git -C "$H" log --oneline -S"Tests (32" -- README_en.md | head -5
echo "rc=$?"

echo
echo "== (2) патч heretic down Q4_K: размер, число хунков, применимость (без применения)"
for f in "$ART/patches/heretic-q4k-down.patch" "$ART/patches/heretic-q4k-down.lf.patch" "$ART/patches/heretic-down-q4k.patch"; do
  if [ -f "$f" ]; then
    echo "-- $(basename "$f"): $(wc -l < "$f") строк / $(wc -c < "$f") байт, хунков $(grep -c '^@@' "$f")"
  else
    echo "-- $(basename "$f"): НЕТ ФАЙЛА"
  fi
done
for f in heretic-q4k-down.patch heretic-q4k-down.lf.patch heretic-down-q4k.patch; do
  p="$ART/patches/$f"
  [ -f "$p" ] || continue
  out=$(git -C "$E" apply --check -p1 --ignore-space-change "$p" 2>&1); rc=$?
  echo "git apply --check $f rc=$rc  $(echo "$out" | head -2 | cut -c1-150)"
done
echo "-- дерево engine не тронуто?"
git -C "$E" status --porcelain | head -8

echo
echo "== (3) размеры её основных артефактов"
wc -l -c "$ART/heretic-q4k-down.md" "$ART/ui-compare.md" "$ART/stock-grid-and-gateway-count.md" "$ART/gw-docs-mirror-check.md" 2>&1 | tail -8
