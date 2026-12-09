#!/usr/bin/env bash
# sync1627_live_seq_2026-11-16.sh - гон живости обеих ног на heretic Q4_K_M (план 1, шаг 3).
# Порядок: strata 4k (гейт) -> strata 96k -> llama 4k -> llama 96k. Каждый запуск пишет
# строку JSON в сессионный лог; rc каждого режима печатается отдельной строкой после режима.
# Общая rc: 0 если все четыре режима rc=0; иначе число упавших режимов.
set -u
G=/e/eXample/Documents/Source/Github/_work_with_llm/glm
LIVE="$G/scripts/sync1624_live_2026-11-16.py"
LOG="$G/2026-11-16_session/sync1613-live-2026-11-16.log"
PY=python

echo "== префлайт ==" | tee -a "$LOG"
nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader > /e/tmp/sync1627-gpu.txt 2>&1
GPURT=$?
echo "gpu_rc=$GPURT compute_apps=$(wc -l < /e/tmp/sync1627-gpu.txt) строк" | tee -a "$LOG"
if [ "$GPURT" -ne 0 ] || [ -s /e/tmp/sync1627-gpu.txt ]; then
  echo "ОТКАЗ: видеокарта занята или зонд не ответил - живость не запускается" | tee -a "$LOG"
  exit 2
fi
for f in "$LIVE" "$G/2026-11-16_session/sync1624-strata-heretic-4k.json" "$G/2026-11-16_session/sync1624-strata-heretic-96k.json"; do
  [ -f "$f" ] || { echo "ОТКАЗ: нет входа $f" | tee -a "$LOG"; exit 2; }
done

fails=0
run_mode() {
  local name="$1"; shift
  echo "" | tee -a "$LOG"
  echo "== $name ==" | tee -a "$LOG"
  "$@" >> "$LOG" 2>&1
  local rc=$?
  echo "rc($name)=$rc" | tee -a "$LOG"
  [ "$rc" -ne 0 ] && fails=$((fails+1))
}

run_mode "strata-4k" "$PY" -X utf8 "$LIVE" strata "$G/2026-11-16_session/sync1624-strata-heretic-4k.json" 2500
run_mode "strata-96k" "$PY" -X utf8 "$LIVE" strata "$G/2026-11-16_session/sync1624-strata-heretic-96k.json" 100000
run_mode "llama-4k" "$PY" -X utf8 "$LIVE" llama 4096 2500 8126
run_mode "llama-96k" "$PY" -X utf8 "$LIVE" llama 98304 100000 8127

echo "" | tee -a "$LOG"
echo "== итог: падений=$fails ==" | tee -a "$LOG"
[ "$fails" -eq 0 ] && exit 0 || exit 1
