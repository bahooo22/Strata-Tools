#!/usr/bin/env bash
# Точечные мерки под четыре подозрения в черновике публикации.
set -u
DOCS=/c/Projects/Strata-3060Ti/docs
GLM=/e/eXample/Documents/Source/Github/_work_with_llm/glm
OUT="$GLM/2026-11-08_session/verify-draft-part3.txt"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

sec() { echo; echo "===== $1 ====="; }

{
sec "1. kv-geometry-2026-11-08.txt (первичник MiB по окнам) целиком"
cat -n "$GLM/2026-11-08_session/kv-geometry-2026-11-08.txt"

sec "2. 128k в отчёте stock-vs-fork EN: строки с 5.5 GiB / 792 MiB / 6 336"
grep -n -e '5\.5 GiB' -e '792' -e '6 336' -e '6336' "$DOCS/reports/2026-11-08-stock-vs-fork.md" "$DOCS/reports/2026-11-08-stock-vs-fork.ru.md" 2>/dev/null | head -20

sec "3. цитата отказa загрузчика стока на IQ4_XS"
grep -rn -e 'expected F32' -e 'BF16, F16 or Q8_0' -e 'ssm_alpha.weight is' "$DOCS" "$GLM/2026-11-08_session" 2>/dev/null | head -15

sec "4. 728.6 и 913.8 (64k super N=1 -> N=4)"
grep -rn -e '728\.6' -e '913\.8' "$DOCS" "$GLM" --include='*.md' 2>/dev/null | grep -v '\.en\.md:' | head -15

sec "5. att_rows: 336 / 448 МиБ и 23 против 17"
grep -rn -e '336' -e '448' "$DOCS/reports/2026-11-08-stock-vs-fork.md" "$GLM/2026-11-02_session/pr2-optimizations.md" "$DOCS/archive/2026-11-02_session/pr2-optimizations.md" 2>/dev/null | head -15

sec "6. pinned арена: цена декода (~10 %) и Limits"
grep -n -e 'decode' -e '10 %' -e '10 %' -e 'Limits' "$DOCS/archive/2026-11-02_session/pr2-optimizations.md" | head -25

sec "7. split-K: оценка tg (2-6 %) и наличие изолированной меры"
grep -rn -e 'split-K' -e 'split K' -e '2-6 %' -e '2…6' -e '2–6' "$DOCS/plan/2026-11-05-optimization-plan.md" | head -20

sec "8. профили KAT: mtp / att_mb / vram_reserve / prefill / ctx"
for f in strata-kat-iq4xs-64k-super strata-kat-iq4xs-80k strata-kat-iq4xs-96k-super-main-fa \
         strata-kat-iq4xs-128k-super-main-fa strata-kat-iq4xs-160k; do
  echo "--- $f"
  cat -n "/c/Projects/Strata-3060Ti/harness/config/$f.json"
done

sec "9. 30-минутный гейт: где он задокументирован и что он останавливает"
grep -rn -e '30 мин' -e '1800' -e 'тайминг-гейт' -e 'wall gate' "$DOCS/measurements/grid-2026-11-08.md" "$DOCS/reports/2026-11-08-stock-vs-fork.md" | head -20

sec "10. stock-strata bat: границы лесенки (32768 по конструкции)"
sed -n '18,32p' "$GLM/2026-11-08_session/run-stock-strata.bat" | cat -n
} > "$OUT" 2>&1
wc -l "$OUT"
