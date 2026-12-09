#!/usr/bin/env bash
# Привязка точек сетки 07.11/08.11 к строкам запуска движка в тех же журналах.
set -u
H=/c/Projects/Strata-3060Ti/harness
DOCS=/c/Projects/Strata-3060Ti/docs
GLM=/e/eXample/Documents/Source/Github/_work_with_llm/glm
OUT="$GLM/2026-11-08_session/verify-draft-part5.txt"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

sec() { echo; echo "===== $1 ====="; }

{
sec "1. 64k-super: нумерованные строки запуска и точек (весь лог, только якоря)"
grep -n -e 'engine started' -e '1504.0' -e 'prompt 64660' "$H/logs/strata-kat-iq4xs-64k-super.log" | head -40

sec "2. 80k: нумерованные строки запуска и точек"
grep -n -e 'engine started' -e '1253.6' -e 'prompt 77378' "$H/logs/strata-kat-iq4xs-80k.log" | head -40

sec "3. полные флаги запуска 07.11: строки engine started от 2026-11-06/07 в этих двух логах"
grep -h -e '2026-11-0[5-7].*engine started' "$H/logs/strata-kat-iq4xs-64k-super.log" "$H/logs/strata-kat-iq4xs-80k.log" | tail -12

sec "4. heretic 64k и 128k: строка запуска + точка 1386.5 / 1026.1"
for f in strata-heretic-q4km-64k strata-heretic-q4km-128k; do
  echo "--- $f"
  ls -l "$H/logs/$f.log" 2>/dev/null
  grep -n -e 'engine started' -e '1386.5' -e '1026.1' "$H/logs/$f.log" 2>/dev/null | head -12
done

sec "5. MTP 2 в англоязычных парах (те же ложные утверждения?)"
grep -rn -e 'MTP 2' "$DOCS/measurements/grid-2026-11-07.en.md" "$DOCS/measurements/grid-2026-11-08.en.md" "$DOCS/reports/2026-11-08-stock-vs-fork.en.md" 2>/dev/null | head -20

sec "6. что говорит profiles.md про 64k/80k KAT (harness-эталон)"
grep -n -e 'MTP 2' -e 'mtp 2' -e '1504' -e 'att-mb 64' "$H/reports/profiles.md" | head -20

sec "7. live_strata.py: как именно склеивается cmdline и что пишется в лог"
sed -n '20,45p' "$GLM/scripts/live_strata.py" | cat -n
} > "$OUT" 2>&1
wc -l "$OUT"
