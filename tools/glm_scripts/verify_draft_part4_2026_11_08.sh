#!/usr/bin/env bash
# Решающая мера: какими флагами реально снимались точки 64k/80k сетки 07.11.
set -u
H=/c/Projects/Strata-3060Ti/harness
DOCS=/c/Projects/Strata-3060Ti/docs
GLM=/e/eXample/Documents/Source/Github/_work_with_llm/glm
OUT="$GLM/2026-11-08_session/verify-draft-part4.txt"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

sec() { echo; echo "===== $1 ====="; }

{
sec "1. grid-2026-11-07.md : 55-80 (дословные команды съёма сетки)"
sed -n '55,80p' "$DOCS/measurements/grid-2026-11-07.md" | cat -n

sec "2. журналы 64k-super и 80k: дата, строка запуска движка, drafts accepted"
for f in strata-kat-iq4xs-64k-super strata-kat-iq4xs-80k strata-kat-iq4xs-96k-super-main-fa strata-kat-iq4xs-160k; do
  echo "--- $f"
  ls -l "$H/logs/$f.log" 2>/dev/null
  grep -m2 -e 'mtp' -e 'reserve' -e 'att' "$H/logs/$f.log" 2>/dev/null | head -6
  echo "drafts-строк: $(grep -c 'drafts accepted' "$H/logs/$f.log" 2>/dev/null)"
  grep -m3 'drafts accepted' "$H/logs/$f.log" 2>/dev/null
done

sec "3. live_strata.py: берёт ли mtp из профиля и что печатает"
grep -n -e 'mtp' -e 'reserve' -e 'att_mb' -e 'args' "$GLM/scripts/live_strata.py" | head -25

sec "4. plan 245-260: строка журнала статуса про KV split-K (+2-6 %)"
sed -n '245,262p' "$DOCS/plan/2026-11-05-optimization-plan.md" | cat -n

sec "5. где в docs утверждено MTP 2 на 64k (все RU-файлы, кроме архивов)"
grep -rn -e 'MTP 2' "$DOCS/measurements" "$DOCS/reports" "$DOCS/harness" "$DOCS/guides" 2>/dev/null | grep -v '\.en\.md:' | head -20

sec "6. где в docs reserve 768/1024 приписан KAT-сетке"
grep -rn -e 'vram-reserve' -e '768' -e '1024' "$DOCS/measurements/grid-2026-11-07.md" "$DOCS/measurements/grid-2026-11-08.md" | head -20

sec "7. профили heretic: mtp / att_mb / reserve (для разграничения)"
for f in 64k 80k 96k 128k 160k; do
  echo "--- strata-heretic-q4km-$f"
  grep -A1 -e '"--mtp"' -e '"--att-mb"' -e '"--vram-reserve-mib"' "$H/config/strata-heretic-q4km-$f.json" 2>/dev/null | tr -d '\n' | sed 's/  */ /g'
  echo
done
} > "$OUT" 2>&1
wc -l "$OUT"
