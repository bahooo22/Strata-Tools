#!/usr/bin/env bash
# Мерка: точные номера строк разделов §3.x и §4.1 в grid-2026-11-08.md, llama-секция
# grid-2026-11-07.md, строки 128k/160k в kv-geometry, причину отсутствия 160k llama.
set -u
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/verify-draft-part6.txt"
G8="C:/Projects/Strata-3060Ti/docs/measurements/grid-2026-11-08.md"
G7="C:/Projects/Strata-3060Ti/docs/measurements/grid-2026-11-07.md"
KVG="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/kv-geometry-2026-11-08.txt"

{
echo "===== 1. grid-2026-11-08.md : 120-182 дословно (нумерация) ====="
awk 'NR>=120 && NR<=182 {printf "%d:%s\n", NR, $0}' "$G8"

echo
echo "===== 2. grid-2026-11-08.md : 200-232 дословно (нумерация) ====="
awk 'NR>=200 && NR<=232 {printf "%d:%s\n", NR, $0}' "$G8"

echo
echo "===== 3. grid-2026-11-07.md : 40-60 дословно (llama-секция, 160k) ====="
awk 'NR>=40 && NR<=60 {printf "%d:%s\n", NR, $0}' "$G7"

echo
echo "===== 4. kv-geometry : строки 1-32 дословно ====="
awk 'NR<=32 {printf "%d:%s\n", NR, $0}' "$KVG"

echo
echo "===== 5. где в docs grid-2026-11-07.md упоминается 160k llama / профиль 160k ====="
grep -n "160k" "$G7"

echo
echo "===== 6. тайминг-гейт: все упоминания 30 мин и гейта в grid-2026-11-08.md ====="
grep -n -E "30 ?мин|30-мин|тайминг-гейт|гейт" "$G8"

echo
echo "===== 7. то же в .en.md (номера строк могут отличаться) ====="
grep -n -E "30.min|gate" "C:/Projects/Strata-3060Ti/docs/measurements/grid-2026-11-08.en.md"
} > "$OUT" 2>&1
wc -l "$OUT"
