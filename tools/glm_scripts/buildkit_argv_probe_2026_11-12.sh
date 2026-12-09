#!/usr/bin/env bash
# Префлайт перенаправления: принимает ли живой носитель комплекта engine/build-kit аргументы
# coder-профилей. Только чтение, модель не грузится.
set -u
OUT=/e/tmp/buildkit-argv-probe-2026-11-12.txt
E=/c/Projects/Strata-3060Ti/engine/build-kit/strata-q36.exe
HELP=$(mktemp); : > "$HELP"
: > "$OUT"
# cwd = каталог exe: рядом лежат cudart/ggml-DLL, иначе старт процесса падает до разбора аргументов
cd "$(dirname "$E")" || exit 3

echo "== exe ==" | tee -a "$OUT"
ls -l "$(cygpath -w "$E")" 2>&1 | tee -a "$OUT"
echo "  sha256(12) = $(sha256sum "$E" | cut -c1-12)" | tee -a "$OUT"

echo ""
echo "== --help: есть ли он вообще (контроль: пустой вывод = проверка не состоялась) ==" | tee -a "$OUT"
"$E" --help > "$HELP" 2>&1
rc=$?
echo "  --help rc=$rc  строк $(wc -l < "$HELP")  байт $(wc -c < "$HELP")" | tee -a "$OUT"
head -6 "$HELP" | tee -a "$OUT"
if [ ! -s "$HELP" ]; then
  echo "  ВХОД ПУСТ: мерка по аргументам не состоится - останавливаюсь" | tee -a "$OUT"
  exit 2
fi

echo ""
echo "== аргументы coder/kitall-профилей против --help (0 = флага нет в справке) ==" | tee -a "$OUT"
for flag in --native --max-context --chunk --batch --no-graph --prefill --mtp --draft-vocab --kv-type \
            --vram-reserve-mib --att-mb --expert-slots --serve --mtp0 --no-mm; do
  printf '  %-22s строк со флагом: %s\n' "$flag" "$(grep -c -F -- "$flag" "$HELP")" | tee -a "$OUT"
done

echo ""
echo "== env-маркеры в справке и в байтах exe ==" | tee -a "$OUT"
grep -i -e SUPER_CHUNK -e FA_LAYER -e "cache-type" "$HELP" | head -8 | tee -a "$OUT"
for m in STRATA_Q36_SUPER_CHUNK STRATA_Q36_FA_LAYER "need %.1f MiB" kv_tok_f32; do
  printf '  байты exe: %-26s вхождений %s\n' "$m" "$(grep -c -F -- "$m" "$E")" | tee -a "$OUT"
done

echo ""
echo "== --version ==" | tee -a "$OUT"
"$E" --version 2>&1 | head -4 | tee -a "$OUT"
echo "  --version rc=${PIPESTATUS[0]}" | tee -a "$OUT"

rm -f "$HELP"
echo ""
echo "digest: $OUT байт $(wc -c < "$OUT")"
