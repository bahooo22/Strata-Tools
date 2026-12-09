#!/usr/bin/env bash
# Живость argv-литералов coder/kitall-профилей в носительном exe + контроль различения.
# Только чтение. Сырое: E:/tmp/buildkit-argv-bytes-2026-11-12.txt
set -u
OUT=/e/tmp/buildkit-argv-bytes-2026-11-12.txt
KIT=/c/Projects/Strata-3060Ti/engine/build-kit
E="$KIT/strata-q36.exe"
: > "$OUT"

echo "== что лежит рядом с exe (DLL должны разрешаться без стенда) ==" | tee -a "$OUT"
ls -1 "$KIT" | head -30 | tee -a "$OUT"
echo "  dll в build-kit: $(find "$KIT" -maxdepth 1 -name '*.dll' | wc -l)" | tee -a "$OUT"

echo ""
echo "== литералы argv из coder/kitall-профилей по байтам exe ==" | tee -a "$OUT"
echo "   контроль: заведомо вымышленный флаг обязан дать 0, иначе мера слепая" | tee -a "$OUT"
for flag in --native --model --max-context --chunk --batch --no-graph --prefill --mtp --draft-vocab \
            --kv-type --vram-reserve-mib --att-mb --expert-slots --serve --bench-pp --dump-full-logits \
            --totally-made-up-flag-xyzzy; do
  printf '  %-22s вхождений в байтах: %s\n' "$flag" "$(grep -c -F -- "$flag" "$E")" | tee -a "$OUT"
done

echo ""
echo "== env-литералы и строки наших патчей ==" | tee -a "$OUT"
for m in STRATA_Q36_SUPER_CHUNK STRATA_Q36_FA_LAYER STRATA_Q36_ATT_MB "need %.1f MiB" \
         "does not fit on this graphics card" "tokens fit here"; do
  printf '  %-38s вхождений: %s\n' "$m" "$(grep -c -F -- "$m" "$E")" | tee -a "$OUT"
done

echo ""
echo "== cubin-arch в exe (3060 Ti = sm_86) ==" | tee -a "$OUT"
grep -a -o -E "sm_(120a|120|86|89|90)" "$E" | sort | uniq -c | tee -a "$OUT"

echo ""
echo "digest: $OUT байт $(wc -c < "$OUT")"
