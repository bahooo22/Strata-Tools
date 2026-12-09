#!/usr/bin/env bash
# Мерка #3: лежат ли наши патчи поверх HEAD апстрима чисто или дублируют его код.
#  A. отличительные литералы наших правок: число вхождений в HEAD и в upstream/main
#  B. места вызова гейтов в движке (один гейт или два)
#  C. наши PR-ветки: есть ли их патч-id уже в upstream/main (git cherry)
set -u
E="/c/Projects/Strata-3060Ti/engine"
UP="upstream/main"
HEAD_SHA=$(git -C "$E" rev-parse --short HEAD)
echo "HEAD=$HEAD_SHA  $UP=$(git -C "$E" rev-parse --short "$UP")"

echo
echo "== A. литералы: HEAD против $UP =="
printf '%-42s %6s %6s  %s\n' ЛИТЕРАЛ HEAD АПСТРИМ ВЕРДИКТ
while IFS='|' read -r label lit; do
  [ -n "$lit" ] || continue
  h=$(git -C "$E" grep -c -F -e "$lit" HEAD 2>/dev/null | awk -F: '{s+=$NF} END{print s+0}')
  u=$(git -C "$E" grep -c -F -e "$lit" "$UP" 2>/dev/null | awk -F: '{s+=$NF} END{print s+0}')
  if [ "$h" -eq 0 ] && [ "$u" -eq 0 ]; then v="нет ни там ни там"
  elif [ "$h" -eq 0 ]; then v="ТОЛЬКО У АПСТРИМА (наш пропал)"
  elif [ "$u" -eq 0 ]; then v="только наш"
  else v="ЕСТЬ У АПСТРИМА ТОЖЕ (дубль)"; fi
  printf '%-42s %6s %6s  %s\n' "$label" "$h" "$u" "$v"
done <<'LIT'
КОНТРОЛЬ вымышленный литерал|zzz_q36_control_xyzzy
наш флаг --att-mb|--att-mb
наш env STRATA_Q36_SUPER_CHUNK|STRATA_Q36_SUPER_CHUNK
наш env STRATA_Q36_FA_LAYER|STRATA_Q36_FA_LAYER
наш env STRATA_Q36_PINNED_LAYERS|STRATA_Q36_PINNED_LAYERS
наш env STRATA_Q36_PROFILE|STRATA_Q36_PROFILE
наш флаг --vram-reserve-mib|--vram-reserve-mib
наш текст alloc_vram|need %.1f MiB, free %.1f MiB
их текст context-fit|does not fit on this graphics card
их функция one_session_fit|one_session_fit
наш квант-фик kv_tok_f32|kv_tok_f32
наш гейт-пре-проверка need > free|free MiB
наш KV-квант q8_0|--kv-type
наш serve errors=replace|errors="replace"
наш страж full_attention_interval|qwen35moe.full_attention_interval
LIT

echo
echo "== B. места вызова гейтов (src/qwen35/q36_engine.cu) =="
F="$E/src/qwen35/q36_engine.cu"
grep -n 'one_session_fit\|kv_tok_f32\|does not fit\|need %.1f MiB\|vram_reserve_mib' "$F" | head -20

echo
echo "== C. наши PR-ветки против $UP (git cherry: '+' = у апстрима нет такого патч-id) =="
for b in $(git -C "$E" for-each-ref --format='%(refname:short)' refs/heads refs/remotes/origin | grep -E 'pr-|q4k-down|q8-kv|upstream-patches' | sort -u); do
  n=$(git -C "$E" rev-list --count "$UP".."$b" 2>/dev/null || echo '?')
  ch=$(git -C "$E" cherry "$UP" "$b" 2>/dev/null | awk '{print substr($1,1,1)}' | sort | uniq -c | tr -d '\n')
  echo "  $b  позже_базы=$n  cherry[+ наших нет у апстрима / - уже есть]:$ch"
done
rc=$?
echo "rc=$rc"
