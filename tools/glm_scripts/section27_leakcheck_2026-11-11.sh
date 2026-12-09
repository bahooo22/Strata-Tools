#!/usr/bin/env bash
# Скан утечек по всем поверхностям §2.7: генераторы, меры, снимок src и производные SVG.
# Производные артефакты обязаны сканироваться отдельно: data.js/SVG наследуют чужой текст из
# источника (правило 03.11), поэтому «чисто в скрипте» не доказывает чистоту опубликованного.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
S="$(cd "$(dirname "$0")" && pwd)"
G="$S/.."
L='E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py'
P='C:/Projects/Strata-3060Ti'
SESS="$G/2026-11-11_session"

python -X utf8 "$L" --version
echo '--- вход (размер каждого файла) ---'
for f in "$S/extract_numbers.py" "$S/make_compare_charts.py" "$S/make_progress_charts.py" \
         "$S/probe_line_keys_2026-11-11.py" "$S/chart_literal_anchors_2026-11-11.py" \
         "$S/chart_sync_check_2026-11-11.py" "$S/fix_regex_leaks_2026-11-11.py" \
         "$S/chart_cell_anchors_2026-11-11.py" "$S/section27_digest_leakcheck_2026-11-11.sh" \
         "$S/publish_compare_charts_gate_2026-11-11.sh" \
         "$S/publish_progress_charts_gate_2026-11-11.sh" "$S/extract_numbers_gate_2026-11-11.sh" \
         "$S/probe_line_keys_gate_2026-11-11.sh" "$G/2026-11-09_session/stageK-chart-data.json" \
         "$P/docs/assets/progress-96k.svg" "$P/docs/assets/windows-vram.svg" \
         "$P/docs/assets/models-windows.svg" "$P/docs/assets/quant-compare.svg" \
         "$P/engine/docs/assets/progress-96k.svg" "$P/engine/docs/assets/windows-vram.svg" \
         "$P/engine/docs/assets/quant-compare.svg" "$P/llama.cpp/bench-3060ti/assets/quant-compare.svg" \
         "$SESS/chart-cell-verdict.json"; do
  if [ -f "$f" ]; then wc -c < "$f" | tr -d '\n'; echo "  $f"; else echo "НЕТ ФАЙЛА  $f"; fi
done

echo '--- скан ---'
python -X utf8 "$L" --prose \
  "$S/extract_numbers.py" "$S/make_compare_charts.py" "$S/make_progress_charts.py" \
  "$S/probe_line_keys_2026-11-11.py" "$S/chart_literal_anchors_2026-11-11.py" \
  "$S/chart_sync_check_2026-11-11.py" "$S/fix_regex_leaks_2026-11-11.py" \
  "$S/chart_cell_anchors_2026-11-11.py" "$S/section27_digest_leakcheck_2026-11-11.sh" \
  "$S/publish_compare_charts_gate_2026-11-11.sh" \
  "$S/publish_progress_charts_gate_2026-11-11.sh" "$S/extract_numbers_gate_2026-11-11.sh" \
  "$S/probe_line_keys_gate_2026-11-11.sh" "$G/2026-11-09_session/stageK-chart-data.json" \
  "$P/docs/assets/progress-96k.svg" "$P/docs/assets/windows-vram.svg" \
  "$P/docs/assets/models-windows.svg" "$P/docs/assets/quant-compare.svg" \
  "$P/engine/docs/assets/progress-96k.svg" "$P/engine/docs/assets/windows-vram.svg" \
  "$P/engine/docs/assets/quant-compare.svg" "$P/llama.cpp/bench-3060ti/assets/quant-compare.svg" \
  "$SESS/chart-cell-verdict.json" \
  > "$SESS/section27-leakcheck.txt" 2>&1
rc=$?
cat "$SESS/section27-leakcheck.txt"
echo "leakcheck rc=$rc (0 чисто, 1 находки, 2 проверка не состоялась)"
exit $rc