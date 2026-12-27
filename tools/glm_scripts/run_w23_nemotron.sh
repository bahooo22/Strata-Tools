#!/usr/bin/env bash
# Драйвер этапа nemotron финальной сетки W23 (после завершения очереди qwen4 на 8197).
# Тот же набор и обвязка, что у qwen4: quality_eval (arc, winogrande, truthfulqa, mmlu, hellaswag,
# gsm8k, math500), HumanEval (max_new 28672), MBPP (974), IFEval (541, max_new 28672).
# Сервер: strata-nemotron.exe --http 8198 --max-ctx 2048 (28.12: договорённость — быстрое окно 2048, thinking off).
# После патча c2a3b343c сервер клампит max_tokens до max_ctx - prompt (как serve.server qwen4), поэтому
# quality_eval с max_tokens=8192 проходит без 400 и упирается в окно (finish=length ~1900 ток.).
# KV fp8 (дефолт W20), финальная сборка F:/tmp/build-main-1226. Идемпотентен: resume по числу строк.
set -u
PORT="${1:-8198}"
Q="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-24_session/w23-quality"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
BENCH="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-06_session/bench_new"
HE="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-05_session/upstream-merge-71/evals/HumanEval.jsonl"
RES="$Q/results-nemotron"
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
EXE="F:/tmp/build-main-1226/strata-nemotron.exe"
GGUF="D:/Strata/models/mradermacher/ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
LOG="$Q/serve_nemotron.log"
export PYTHONPATH="F:/tmp/pylibs${PYTHONPATH:+:$PYTHONPATH}"

mkdir -p "$RES" "$CODE"
rows() { [ -f "$1" ] && wc -l < "$1" | tr -d ' ' || echo 0; }
total_parquet() { $PY -c "import pyarrow.parquet as p,sys;print(p.ParquetFile(sys.argv[1]).metadata.num_rows)" "$1" 2>/dev/null; }
say() { echo "[$(date +%H:%M:%S)] $*" | tee -a "$RES/queue.log"; }
q4_alive() { curl -s -m 5 -o /dev/null -w '%{http_code}' "http://127.0.0.1:8197/v1/models" 2>/dev/null; }
nemo_alive() { curl -s -m 5 "http://127.0.0.1:$PORT/health" 2>/dev/null | grep -q ok; }

ensure_server() {
  nemo_alive && return 0
  say "starting nemotron server on $PORT"
  PATH="F:/CUDA/cuda-13.3/bin:F:/CUDA/cuda-13.3/bin/x64:$PATH" \
    STRATA_NEMO_KV_MIX=fp8 STRATA_NEMOTRON_HTTP_BATCH=1024 nohup "$EXE" --model "$GGUF" --http "$PORT" --max-ctx 2048 --vram-frac 0.96 > "$LOG" 2>&1 &
  for _ in $(seq 1 60); do
    nemo_alive && { say "nemotron server up"; return 0; }
    sleep 5
  done
  say "nemotron server not ready (see $LOG)"; return 1
}

if [ "$(q4_alive)" = "200" ]; then
  say "qwen4 queue server on 8197 still alive: finish it first (run_w23_queue.sh), then rerun this"; exit 1
fi
ensure_server || exit 1

HS=$(total_parquet F:/tmp/evals/hellaswag_val.parquet); HS="${HS:-10042}"
GS=$(total_parquet F:/tmp/evals/gsm8k_test.parquet);    GS="${GS:-1319}"
MM=$(total_parquet F:/tmp/evals/mmlu_test.parquet);      MM="${MM:-14042}"
AR=$(total_parquet F:/tmp/evals/arc_challenge_test.parquet); AR="${AR:-1172}"
WG=$(total_parquet F:/tmp/evals/winogrande_val.parquet); WG="${WG:-1267}"
TQ=$(total_parquet F:/tmp/evals/truthfulqa_mc_val.parquet); TQ="${TQ:-817}"

stage_eval() {
  local name="$1" target="$2" have
  have=$(rows "$RES/$name.jsonl")
  if [ "$have" -ge "$target" ]; then say "$name already complete ($have/$target)"; return 0; fi
  say "$name start from $have/$target"
  ( cd "$Q" && $PY quality_eval.py --port "$PORT" --model nemotron --out results-nemotron \
      --tests "$name" --start "$have" ${TH_ARGS[@]+"${TH_ARGS[@]}"} >> "eval_nemo_$name.log" 2>&1 )
  say "$name finished: $(rows "$RES/$name.jsonl")/$target"
}

stage_eval arc "$AR"
stage_eval winogrande "$WG"
stage_eval truthfulqa "$TQ"
stage_eval mmlu "$MM"
stage_eval hellaswag "$HS"
stage_eval gsm8k "$GS"
stage_eval math500 500

HE_TOTAL=$(wc -l < "$HE" | tr -d ' ')
if [ "$(rows "$CODE/nemotron.jsonl")" -ge "$HE_TOTAL" ]; then
  say "humaneval already complete"
else
  say "humaneval start from $(rows "$CODE/nemotron.jsonl")/$HE_TOTAL"
  ( cd "$S" && $PY eval_humaneval_2026-12-05.py --port "$PORT" --max-new "$MAX_NEW" \
      --out "$CODE" --tag nemotron --resume "$CODE/nemotron.jsonl" --data "$HE" ${TH_ARGS[@]+"${TH_ARGS[@]}"} >> "$CODE/nemotron-humaneval.log" 2>&1 )
  say "humaneval finished: $(rows "$CODE/nemotron.jsonl")/$HE_TOTAL"
fi

MB_TOTAL=$(wc -l < "$BENCH/mbpp-mbpp.jsonl" | tr -d ' ')
if [ "$(rows "$CODE/nemotron-mbpp.jsonl")" -ge "$MB_TOTAL" ]; then
  say "mbpp already complete"
else
  say "mbpp start (jsonl пишется построчно; resume по строкам)"
  ( cd "$S" && $PY new_bench_2026-12-06.py --suite mbpp --port "$PORT" --limit "$MB_TOTAL" \
      --max-new "$MAX_NEW" --tag nemotron-mbpp --out "$CODE" ${TH_ARGS[@]+"${TH_ARGS[@]}"} >> "$CODE/nemotron-mbpp.log" 2>&1 )
  say "mbpp finished"
fi

IF_TOTAL=$(wc -l < "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-07_session/bench_new/data/ifeval_input.jsonl" | tr -d ' ')
have=$(rows "$RES/ifeval.jsonl")
if [ "$have" -ge "$IF_TOTAL" ]; then
  say "ifeval already complete ($have/$IF_TOTAL)"
else
  say "ifeval start from $have/$IF_TOTAL"
  ( cd "$Q" && $PY ifeval_eval.py --port "$PORT" --model nemotron --out results-nemotron \
      --start "$have" --max-new "$MAX_NEW" ${TH_ARGS[@]+"${TH_ARGS[@]}"} >> "eval_nemo_ifeval.log" 2>&1 )
  say "ifeval finished: $(rows "$RES/ifeval.jsonl")/$IF_TOTAL"
fi

$PY "$S/w23_summary_from_rows.py" "$RES" --write >> "$RES/queue.log" 2>&1 || true
say "=== nemotron queue drained ==="
