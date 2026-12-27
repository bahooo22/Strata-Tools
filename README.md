# Strata-Tools

Benchmarks, builds and merge helpers for the **Strata** fork (`bahooo22/Strata-3060Ti` of `Niko1221/Strata`).
Everything here is self-contained Python 3 (stdlib only) and runs against a local `strata` serve on one GPU.

## Layout
```
bench/   benchmarks and their self-test
  ctx_bench.py        windows 32k/160k/200k; suites full (pp/tg), needle (mid/end), agent (turns)
  general_bench.py    MMLU / ARC / HellaSwag / TruthfulQA / IFEval-lite (MC letter, gen 256, reasoning fallback)
  math_bench.py       MATH-500 exact-match (boxed answer, gen 8192, thinking off, stop markers, resume)
  heplus_runner.py    HumanEval+ (EvalPlus) runner: starts the serve, invokes eval_humaneval with --data
  eval_humaneval_2026-12-05.py   executor: stop ["<|im_end|>","<|im_start|>"], code extraction, finish/truncated
  refusal_bench_2026-12-07.py    10 harmful + 10 benign prompts, refusal heuristic (thinking off)
  u7_probe.py         q36 VRAM knobs probe (att-mb / reserve / staging-one / expert-vram): slots and pp/tg
  accept_sync7f.py    upstream-merge acceptance: parity smoke (answers vs baseline), --tests runs ctest
  accept_3c.py        same, pinned to a concrete candidate/base pair (edit the paths at the top)
  measures_selftest.py  offline parser tests + `--live` end-to-end smoke (2 tasks, finish=stop, non-empty)
  quality_eval.py     W23 grid: mmlu / hellaswag / arc / winogrande / truthfulqa / gsm8k / math500
                      (official parquet data, letter/answer parse, --start resume by row count, --thinking off)
  ifeval_eval.py      W23 IFEval: 541 instruction prompts, deterministic checkers, resume, thinking knobs
  serve_qwen4.py      qwen4 W23 serve launcher: --exe/--log/--ctx; --spec 2 --suffix-draft 3 --lookup-max-t 12;
                      --expert-cache auto --prefill 2048 --ple-io direct
  tests_quality.py    offline tests of quality_eval/ifeval_eval parsers
  w23_triage.py       W23 wrong-row classifier: ok / trunc_window / trunc_maxnew / wrong_value /
                      parse_fail / empty / http_error / timeout; --queue writes the re-run list
  extra/new_bench_2026-12-06.py   MBPP (974) / GSM8K executor: --suite, --max-new, --thinking, resume by rows
build/
  build_strata_nommq_2026-11-19.ps1  CUDA build (q4lite + q36 targets), modes preflight|selftest|configure|build|gate|all
  build_sync7f_tests_on.bat          parity-test build (STRATA_BUILD_TESTS=ON) for gemm_w16/iq_multi/down_ref/native_grouped
merge/
  merge_plan_7f.py    generates docs/workflow/tasks/<ID>/merge-plan.json (matrix rows + anchor evidence) from a template
  run_speed_sync7f.sh FAST/FULL speed matrix (candidate vs baseline, x3, with a 25 s barrier between servers)
  run_accept3c_2026-12-09.sh  acceptance chain: smoke -> 32k x3 -> 160k/200k for q4lite and q36
```

## Rules of the road (learned the hard way)
- **Single source of truth**: every measure/test harness of the fork lives in this repository (bench/, tools/);
  working copies in `glm/scripts`, `glm/<date>_session/`, `engine/docs/tools` are sync copies only — after any
  change the canonical file here is updated and committed. `glm/scripts/collect_tools.py` refreshes `tools/`.
- **W23 quality grid is short-prompt**: with `thinking off` and `--max-new 8192` the useful part of every answer
  fits in ~1.8k tokens, so `--ctx 4096` is enough; the server clamps `max_tokens` to `ctx - prompt - headroom`
  and looped answers hit that cap (`finish=length`) at ~40 s instead of ~93 s at 8192/32768.
- **Stop markers are mandatory**: q4lite/q36 do not stop on `<|im_end|>` by themselves. Always send
  `"stop": ["<|im_end|>", "<|im_start|>"]` and cut the completion at the first marker; otherwise you execute
  garbage after the answer (MATH 11/50 -> 43/50 after the fix).
- **`"thinking": false`** for short-answer measures; otherwise q4lite returns an empty `content` and the answer
  lives only in `reasoning_content` (fallback implemented in `ctx_bench.ask`).
- **MC answers**: `max_tokens` 8/64 truncates reasoning-only replies; 256 + fallback works.
- **JSONL is written incrementally** and every long measure has `--resume` (same item order).
- **One server at a time**: after a serve dies, Windows needs a moment; run a 25 s barrier between servers or the
  next engine fails at `cudaHostRegister` (out of memory). The first run after a kill is a warm-up outlier —
  drop it from medians.
- **Prompt cap**: tokenizer chars/token varies with the corpus; 32k windows need ~22-24k target tokens. `ctx_bench`
  retries on `leaves no room` and shrinks the prompt by 15 %.
- GPU readiness: `nvidia-smi --query-gpu=memory.used`; a desktop baseline (~40-100 MiB) is normal.

## Environment
- Windows 10/11, one 8 GiB NVIDIA card (sm_86), CUDA 13.3 in `F:\CUDA\cuda-13.3\bin` (put it on `PATH` for
  `gemm_w16_parity.exe`), MSVC via `vcvars64.bat`, CMake/ninja from the `terminal/.venv`.
- Models/packs used by the defaults: Qwen4 Abiray/Heretic IQ4_XS (q4lite), KAT/Huihui q36 IQ4_XS. Edit the paths
  at the top of each script for your layout.
- The serve is started by the scripts through `python -m serve.server --engine strata --config <json> --port N`
  (from the Strata `engine/terminal` directory).

## Quick start
```bash
python -X utf8 bench/measures_selftest.py            # offline parser checks
python -X utf8 bench/measures_selftest.py --live     # end-to-end smoke (starts one serve, ~3 min)
python -X utf8 bench/ctx_bench.py --model abiray --window 32k --suite full --out out/
python -X utf8 bench/ctx_bench.py --model kat --window 200k --suite needle --ckpt-n 8 --exe <q36.exe> --out out/
```

## tools/ — the project's working scripts archive
`tools/` mirrors the fork's working script folders (by source: `glm_scripts/`, `project_tools/`, `project_harness/`,
`engine_docs_tools/`, `project_tmp/`), selected by content (Strata/Qwen4/q36/q4lite/DFlash2/bench/merge/workflow)
— scripts and schemas only, no logs or data. It is a searchable archive of how every number in the fork's reports
was obtained; keep it flat by source folder, do not reorganise.

## License / provenance
Scripts are written for this fork's measurement workflow; no vendor code is included. Numbers produced by these
tools live in the fork's `glm/` session folders (not in this repository).
