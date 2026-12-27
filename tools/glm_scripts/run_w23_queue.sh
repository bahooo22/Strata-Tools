#!/usr/bin/env bash
# Драйвер международной сетки качества W23 (qwen4) против живого сервера на порту 8197.
# Идемпотентен: каждый этап пропускается, когда нужное число строк уже записано, и
# возобновляется по --start / --resume, поэтому перезапуск после лимита фонового окна безопасен.
# 用法: bash run_w23_queue.sh [PORT]   (по умолчанию 8197)
set -u
PORT="${1:-8197}"
Q="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-24_session/w23-quality"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
BENCH="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-06_session/bench_new"
HE="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-05_session/upstream-merge-71/evals/HumanEval.jsonl"
RES="$Q/results-qwen4"
CODE="$RES/code"
PY="python -X utf8"

# Регуляторы мышления (opt-in): THINK_MODE=off|on|low|high|xhigh; THINK_BUDGET=N (0 = без лимита).
# Дефолты с 26.12 23:20 (слово хозяйки): основная сетка БЕЗ мыслей (off), max-new 8192; неверные/неполные пересъём — потом с мыслью (rethink).
THINK_MODE="${THINK_MODE:-off}"
THINK_BUDGET="${THINK_BUDGET:-0}"
MAX_NEW="${MAX_NEW:-8192}"      # 27.12: по замерам ответ/код готов к ~1.2k токенов, дальше только повторы
TH_ARGS=()
[ -n "$THINK_MODE" ] && TH_ARGS+=(--thinking "$THINK_MODE")
[ "$THINK_BUDGET" != "0" ] && TH_ARGS+=(--thinking-budget "$THINK_BUDGET")
# фоновая оболочка инициализирует PATH иначе: powershell полным путём
WSP="C:/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
# pyarrow живёт вне системного окружения (also how quality_eval.py imports it)
export PYTHONPATH="F:/tmp/pylibs${PYTHONPATH:+:$PYTHONPATH}"
LOG="$Q/queue.log"

rows() { [ -f "$1" ] && wc -l < "$1" | tr -d ' ' || echo 0; }
total_parquet() { $PY -c "import pyarrow.parquet as p,sys;print(p.ParquetFile(sys.argv[1]).metadata.num_rows)" "$1" 2>/dev/null; }
say() { echo "[$(date +%H:%M:%S)] $*" | tee -a "$LOG"; }
alive() { curl -s -m 5 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/v1/models" 2>/dev/null; }

wait_server() {
  for _ in $(seq 1 40); do
    [ "$(alive)" = "200" ] && return 0
    say "server not ready (http=$(alive)), waiting"; sleep 15
  done
  return 1
}

# один писатель на файл: сироты от прошлых обрезанных окон дописывали бы дубли
kill_stray_evals() {
  "$WSP" -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { \$_.CommandLine -match 'quality_eval|eval_humaneval|new_bench|ifeval_eval' } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force }" >/dev/null 2>&1
  sleep 2
}

# MMLU догоняется циклом: фоновое окно обрывается на 2 ч, возобновление берёт число записанных строк
mmlu_loop() {
  local total have
  total=$(total_parquet F:/tmp/evals/mmlu_test.parquet); total="${total:-14042}"
  while :; do
    have=$(rows "$RES/mmlu.jsonl")
    [ "$have" -ge "$total" ] && { say "MMLU complete ($have/$total)"; return 0; }
    if ! wait_server; then say "mmlu: server down, retry in 60s"; sleep 60; continue; fi
    say "mmlu resume from $have/$total"
    ( cd "$Q" && $PY quality_eval.py --port "$PORT" --model qwen4 --out results-qwen4 \
        --tests mmlu --start "$have" ${TH_ARGS[@]+"${TH_ARGS[@]}"} >> "eval_mmlu_tail.log" 2>&1 )
    sleep 20
  done
}

# quality_eval-этап: $1 имя теста, $2 ожидаемое число строк
stage_eval() {
  local name="$1" target="$2" have
  have=$(rows "$RES/$name.jsonl")
  if [ "$have" -ge "$target" ]; then say "$name already complete ($have/$target)"; return 0; fi
  wait_server || { say "$name skipped: server down"; return 1; }
  kill_stray_evals
  say "$name start from $have/$target"
  ( cd "$Q" && $PY quality_eval.py --port "$PORT" --model qwen4 --out results-qwen4 \
      --tests "$name" --start "$have" ${TH_ARGS[@]+"${TH_ARGS[@]}"} >> "eval_$name.log" 2>&1 )
  say "$name finished: $(rows "$RES/$name.jsonl")/$target"
}

say "=== queue up on port $PORT ==="
kill_stray_evals
mmlu_loop

HS=$(total_parquet F:/tmp/evals/hellaswag_val.parquet);  HS="${HS:-10042}"
GS=$(total_parquet F:/tmp/evals/gsm8k_test.parquet);     GS="${GS:-1319}"
stage_eval hellaswag "$HS"
stage_eval gsm8k "$GS"
stage_eval math500 500

# HumanEval pass@1 (полные ответы, max_new 28672 при ctx 32768)
HE_TOTAL=$(wc -l < "$HE" | tr -d ' ')
mkdir -p "$CODE"
if [ "$(rows "$CODE/humaneval.jsonl")" -ge "$HE_TOTAL" ]; then
  say "humaneval already complete"
else
  wait_server || say "humaneval skipped: server down"
  ( cd "$S" && $PY eval_humaneval_2026-12-05.py --port "$PORT" --max-new "$MAX_NEW" \
      --out "$CODE" --tag humaneval --resume "$CODE/humaneval.jsonl" \
      --data "$HE" ${TH_ARGS[@]+"${TH_ARGS[@]}"} >> "$CODE/humaneval.log" 2>&1 )
  say "humaneval finished: $(rows "$CODE/humaneval.jsonl")/$HE_TOTAL"
fi

# MBPP (257 задач, тот же потолок генерации)
MB_TOTAL=$(wc -l < "$BENCH/mbpp-mbpp.jsonl" | tr -d ' ')
if [ "$(rows "$CODE/mbpp-qwen4.jsonl")" -ge "$MB_TOTAL" ]; then
  say "mbpp already complete"
else
  wait_server || say "mbpp skipped: server down"
  ( cd "$S" && $PY new_bench_2026-12-06.py --suite mbpp --port "$PORT" --limit "$MB_TOTAL" \
      --max-new "$MAX_NEW" --tag qwen4 --out "$CODE" ${TH_ARGS[@]+"${TH_ARGS[@]}"} >> "$CODE/mbpp.log" 2>&1 )
  say "mbpp finished"
fi

# IFEval (инструкции)
IF_TOTAL=$(wc -l < "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-07_session/bench_new/data/ifeval_input.jsonl" | tr -d ' ')
stage_ifeval() {
  local have; have=$(rows "$RES/ifeval.jsonl")
  if [ "$have" -ge "$IF_TOTAL" ]; then say "ifeval already complete ($have/$IF_TOTAL)"; return 0; fi
  wait_server || { say "ifeval skipped: server down"; return 1; }
  say "ifeval start from $have/$IF_TOTAL"
  ( cd "$Q" && $PY ifeval_eval.py --port "$PORT" --model qwen4 --out results-qwen4 \
      --start "$have" --max-new "$MAX_NEW" ${TH_ARGS[@]+"${TH_ARGS[@]}"} >> "eval_ifeval.log" 2>&1 )
  say "ifeval finished: $(rows "$RES/ifeval.jsonl")/$IF_TOTAL"
}
stage_ifeval

say "=== queue drained: $(cat "$RES/summary.jsonl" 2>/dev/null | wc -l) summary rows ==="
