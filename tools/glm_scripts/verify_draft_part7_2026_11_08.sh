#!/usr/bin/env bash
# Мерка: дословные строки всех мест, где нужно исправить (а) «64k KAT — MTP 2»,
# (б) ложную причину остановки стоковой лесенки, (в) приписанные KAT флаги heretic.
set -u
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/verify-draft-part7.txt"
D="C:/Projects/Strata-3060Ti/docs"
H="C:/Projects/Strata-3060Ti/harness"

{
echo "===== A. grid-2026-11-07.md : 1-35 ====="
awk 'NR>=1 && NR<=35 {printf "%d:%s\n", NR, $0}' "$D/measurements/grid-2026-11-07.md"

echo
echo "===== B. grid-2026-11-07.en.md : 1-35 ====="
awk 'NR>=1 && NR<=35 {printf "%d:%s\n", NR, $0}' "$D/measurements/grid-2026-11-07.en.md"

echo
echo "===== C. grid-2026-11-08.md : 44-48 и 222-227 и 413-427 ====="
awk 'NR>=44 && NR<=48 {printf "%d:%s\n", NR, $0}' "$D/measurements/grid-2026-11-08.md"
awk 'NR>=222 && NR<=227 {printf "%d:%s\n", NR, $0}' "$D/measurements/grid-2026-11-08.md"
awk 'NR>=413 && NR<=427 {printf "%d:%s\n", NR, $0}' "$D/measurements/grid-2026-11-08.md"

echo
echo "===== D. grid-2026-11-08.en.md : 44-48 и 227-232 и 428-442 ====="
awk 'NR>=44 && NR<=48 {printf "%d:%s\n", NR, $0}' "$D/measurements/grid-2026-11-08.en.md"
awk 'NR>=227 && NR<=232 {printf "%d:%s\n", NR, $0}' "$D/measurements/grid-2026-11-08.en.md"
awk 'NR>=428 && NR<=442 {printf "%d:%s\n", NR, $0}' "$D/measurements/grid-2026-11-08.en.md"

echo
echo "===== E. stock-vs-fork.md : 113-125, 248-262, 270-280 ====="
awk 'NR>=113 && NR<=125 {printf "%d:%s\n", NR, $0}' "$D/reports/2026-11-08-stock-vs-fork.md"
awk 'NR>=248 && NR<=262 {printf "%d:%s\n", NR, $0}' "$D/reports/2026-11-08-stock-vs-fork.md"
awk 'NR>=270 && NR<=280 {printf "%d:%s\n", NR, $0}' "$D/reports/2026-11-08-stock-vs-fork.md"

echo
echo "===== F. stock-vs-fork.md : раздел 6 оговорки (поиск «30-minute» и «wall gate») ====="
grep -n -E "30.minute|wall gate|time gate|stops at 32" "$D/reports/2026-11-08-stock-vs-fork.md"
echo "--- ru:"
grep -n -E "30 ?мин|тайминг|останов|лесенк" "$D/reports/2026-11-08-stock-vs-fork.ru.md"

echo
echo "===== G. stock-vs-fork.ru.md : 108-120, 260-272 ====="
awk 'NR>=108 && NR<=120 {printf "%d:%s\n", NR, $0}' "$D/reports/2026-11-08-stock-vs-fork.ru.md"
awk 'NR>=260 && NR<=272 {printf "%d:%s\n", NR, $0}' "$D/reports/2026-11-08-stock-vs-fork.ru.md"

echo
echo "===== H. profiles.md : 166-180 и 288-300 ====="
awk 'NR>=166 && NR<=180 {printf "%d:%s\n", NR, $0}' "$H/reports/profiles.md"
awk 'NR>=288 && NR<=300 {printf "%d:%s\n", NR, $0}' "$H/reports/profiles.md"

echo
echo "===== I. тайминг-гейт: где в docs задано число (30 минут) ====="
grep -rn -E "30 ?мин|30.min|1800 ?s|тайминг-гейт" "$D/measurements" "$D/reports" "$H/reports" 2>/dev/null
} > "$OUT" 2>&1
wc -l "$OUT"
