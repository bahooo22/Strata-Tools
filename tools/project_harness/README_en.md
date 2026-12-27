# Strata-3060Ti: harness

Gateway with memory and compaction, configs and launch scripts for two engines on one machine:
**llama.cpp** and **Strata** (`q36`). Hardware: i7-4790K, 32 GB DDR3, RTX 3060 Ti 8 GB, Windows 11.
Project root — `E:\eXample\Documents\Source\Github\Strata-3060Ti` (see `..\README.md`).

## Measured (2026-11-05, window filled)

| Profile | ctx | pp | tg |
| --- | ---: | ---: | ---: |
| Strata, KAT IQ4_XS, MTP 2 + dv8192, prefill 2048, att 64, res 512 | 64k | 1026.8 | 21.7 |
| Strata, KAT IQ4_XS, **super-chunk N=4**, MTP 0 | 64k | **913.8** | 19.4 |
| llama, KAT IQ4_XS, `-ub 2048`, ncmoe 28 | 64k | 697.5 | 24.37 |
| llama, KAT Q5, `-ub 2048`, ncmoe 32 | 64k | 192.4 | 20.2 |
| llama, llmfan Q5, `-ub 2048`, ncmoe 32 | 64k | 198.5 | 20.3 |
| Strata, KAT IQ4_XS, prefill 2048, att 64, res 512 | 80k | 1044 | **22.7** |
| Strata, KAT IQ4_XS, prefill 2048, att 64, res 512 | 96k | **1053** | **24.0** |
| Strata, KAT IQ4_XS, **super-chunk N=4**, MTP 0 | 96k | **1024.0** | 17.2 |
| Strata, KAT IQ4_XS, prefill 2048, res 1024 | 128k | 648.3 | 14.0 |
| Strata, KAT IQ4_XS, **super-chunk N=4**, MTP 0 | 128k | **813.4** | 15.7 |
| Strata, HauhauCS IQ4_XS, **super-chunk N=4**, MTP 0 | 128k | **810.3** | 15.2 |
| llama, KAT IQ4_XS, `-ub 8192`, ncmoe 30, pinned | 128k | 873.6 | 19.7–21.5 |
| llama, KAT IQ4_XS, `-ub 8192`, ncmoe 32, pinned (2026-11-09 audit, SSD) | 128k | 866.55 | 18.77 |
| llama, HauhauCS IQ4_XS, `-ub 8192`, ncmoe 32, pinned (2026-11-09 audit) | 128k | 876.99 | 19.34 |

Super-chunk is enabled with `STRATA_Q36_SUPER_CHUNK=4` (1 = the old path, bit-identical);
N=4 over N=1: +25 % at 64k, +28 % at 96k, +21 % pp at 128k. Details in
`engine\docs\research\super-chunk.md`.

Strata KV types: `fp32/q8_0/q5_1/q5_0/q4_0`; at 48k q4_0 gives +72 % over fp32. Details:
`docs\kv-quantization.md`, `docs\mtp-vs-not.md`, `docs\engines-comparison.md`.

## Windows: fits, slots and quality (2026-11-07)

| Window | Fits | S slots | Free VRAM | MTP | Quality full/number | Status |
| ---: | --- | ---: | ---: | --- | --- | --- |
| 64k | yes | 28 | — | 2 | — (needle not run) | working |
| 80k | yes | ~25 | — | 2 | — | working |
| 96k | yes | 17 | — | 2 (fast) / 0 (super) | full 3/3 (series K=3), number 3/3 | working |
| 128k | yes | 7–20 | — | 0 | full 5/7 (series K=3+mid), number 7/7 | working with caveat |
| 160k | yes | 9 | 1.88 GiB | 0 | full 7/7 (series K=3+mid), number 7/7 | working with a resource caveat |
| 256k | only NO_MMQ | 11 | 1.23 GiB | 0 | mid full 1/1, end not run | cancelled (too slow) |

**S** is the number of expert slots per layer kept in VRAM; the other experts run on the CPU pool, so S sets
the PCIe/CPU-vs-GPU balance and affects pp/tg. **256k fits only with `STRATA_Q36_NO_MMQ=1`**: the MMQ staging
buffers (0.8 GiB) are not allocated and the prompt runs on the native grouped kernels; without it, ~140–180 MiB
are missing even at zero slots. **`full`** means the whole code (3 words + 4 digits) is in the answer,
**`number`** means only the correct number; the 96k series (K=3) gave full 3/3 at end and end90, number 3/3,
the 128k series gave full 5/7 with number 7/7; the 160k series gave full 7/7 with number 7/7. So “fits” and
“guarantees the full code” are different axes: at 128k two ends out of seven returned only the number, at 160k
all seven were full; 160k is working by quality but needs S=9 and about 5 min TTFT. 256k was cancelled as too
slow — a mid at 237,982 tokens took 88 min 5 s (45.0 pp), and the end was not run.

**The measurement grid** is 64k/80k/96k/128k/160k. Windows below 64k are excluded as too small;
16k and below remain only as historical points in `docs/measurements/`. **4k is not a window** but a
service logits/SHA gate: it verifies bit-exact generation after kernel changes.

**FA is enabled in the profiles (2026-11-07).** The 64k–160k configs carry `env`:
`STRATA_Q36_FA_LAYER=all`, `STRATA_Q36_SUPER_CHUNK=4`. At 96k FA gives +31.6 % pp
(attention 61.5 → 40.9 s). Quality: needle 96k — 7/7, 160k — 7/7; at 4k the first 8 tokens match
the base. Generation is not bit-exact (fp16 K/V) — a deliberate price for speed.

## Hardware and software

- CPU i7-4790K, 32 GB DDR3, GPU RTX 3060 Ti 8 GB (`10de:2489`); Windows 11;
- CUDA 13.3 at `C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3`, Visual Studio 18 Professional on `F:`;
- Python and packages — `..\engine\.venv`; cmake/ninja from the venv;
- models — `D:\Strata\models`; tokenizer packs — `D:\Strata\packs`.

## Quick start

```bat
cd harness\scripts
check_env.bat
build_strata.bat
run_strata_chat.bat kat-iq4xs      :: 8082
run_llama_q5_48k.bat               :: 8081
pick.bat                           :: gateway 8080
```

Ports: gateway 8080, llama 8081, Strata 8082. One backend at a time (32 GB RAM).

## Build

`build_strata.bat` builds `strata` and `strata-q36` for sm_86 in `..\engine\build`, taking `ggml`
from the sibling git clone `..\llama.cpp` (`-DSTRATA_GGML_DIR`). Nothing is written to `C:`.

## Profiles

| Config | Model | Model file | ctx | MTP | KV |
| --- | --- | --- | ---: | --- | --- |
| `config\strata-kat-iq4xs.json` | KAT IQ4_XS | `D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf` | 16 384 | `--mtp 2 --draft-vocab 8192` | q4_0 |
| `config\strata-kat-q5.json` | KAT Q5 (ssm Q8_0) | `D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-Q5_K_M-ssm-f32.gguf` | 48 000 | `--mtp 0` | q4_0 |
| `config\strata-llmfan-q5.json` | llmfan Q5 | `D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Q5_K_M.gguf` | 48 000 | `--mtp 0` | q4_0 |

"llmfan Q5" and "heretic" are the same llmfan46 model in two quants, not two models:
`strata-llmfan-q5-*` reads `...heretic-Native-MTP-Preserved-Q5_K_S.gguf` (22.91 GiB, MTP
block kept), while `strata-heretic-q4km-*` reads `...heretic-Q4_K_M.gguf` (19.78 GiB, 40
layers, no MTP tensors). The paths come from each config's own `--native` value.

The old HauhauCS configs are gone: those weights were removed. Q5 in Strata is slower than
IQ4_XS (16k: 30.4 vs 42.1) — for accuracy, not speed.

## Gateway (one entry point)

`gateway\server.py` on 8080: SQLite ledger, rebuild boundary, compaction
(deterministic/llm/mixed), checkpoints and MEMORY.md, CCR archive, admin UI. Backends on 8081
and 8082, one at a time; `/v1/models` marks them with `-llama` / `-strata` suffixes.

```bat
pick.bat
python gateway\gateway-cli.py stats
python gateway\gateway-cli.py compact --mode mixed
```

Server management through the gateway (profiles live in `gateway\config.json` → `profiles`):

| API | Purpose |
| --- | --- |
| `GET /admin/api/models` | profile list: slug, engine, model, port, running |
| `POST /admin/api/launch {"slug":"strata-kat-iq4xs"}` | stop the current backend, start the profile, wait for `/health` |
| `POST /admin/api/stop` | stop the process started by the gateway |

One backend at a time (32 GB RAM). Strata profiles reference `..\config\strata-*.json`;
llama profiles carry exe, model and arguments. The same is on the `/admin` page.

Tests (32, stdlib unittest):

```bat
..\engine\.venv\Scripts\python.exe -m unittest discover -s gateway\tests -v
```

`db` and `memory_dir` in `gateway\config.json` are absolute; `pick.bat` cds into the harness,
so checkpoints do not depend on the current directory.

## Qoder BYOK

Qoder: **Settings → Models → Custom → OpenAI Compatible**. URL `http://127.0.0.1:8080/v1`
(gateway) or `http://127.0.0.1:8082/v1` (Strata) directly; any key; model
`kat-iq4xs-strata` / `llmfan-q5-llama`.

## Portable kit (`kit/`)

`kit\START.bat <model.gguf> [-DryRun]` — one click: detect → classify → recommend → launch.
The kit detects the configuration (8/16/24/32 GB and a weak card), prints the window and the
parameters with a link to the model they were tuned for, and warns when the card is far below
the stand. Models are not included. The source of truth is `engine` (main, kit-all merged in
`fa5544e2`), which is the `-StrataSrc` default, so the carrier build needs no tree path:
`scripts\build_kit.ps1 -Engines strata -GgmlDir ..\llama-3cf`
(arch 86;89;120), packaging — `scripts\pack_kit.ps1`. Details — `kit\README.en.md`.
The `scripts\build_kit.ps1 -SelfTest` gate (46 controls) must stay green on both interpreters:
the cold-measure wrappers call the system PowerShell 5.1, the packer runs on pwsh 7.

Runs on this build are described by four profiles: `config\strata-kitall-96k-super.json` and
`...-128k-super.json` are the control, their `env` is empty so super-chunk stays at the default
`super_n = 1` (`src/qwen35/q36_engine.cu:1373`); `...-fa-super.json` is the same window with
`STRATA_Q36_FA_LAYER=all` and `STRATA_Q36_SUPER_CHUNK=4`. Shared by all four: windows 98 304 and
131 072, KV `q4_0`, `--mtp 0`, `--prefill 2048`, `--no-graph`, free-VRAM gate 6000 MiB.

## Troubleshooting

- 503 on `/health` — RAM/VRAM gate, see `logs\strata-*.log`;
- 502 on chat — backend down or port busy (`netstat -ano | findstr 8081`);
- no checkpoint — check absolute `memory_dir` and permissions;
- model fails to load — `check_env.bat`, then `docs\model-compatibility.md`.

## Layout

```
harness\
  config\      strata-kat-iq4xs.json, strata-kat-q5.json, strata-llmfan-q5.json
  docs\        25 documents: measurements, KV, MTP, gateway, unlock, toolchain
  gateway\     server.py, store.py, boundary.py, compact.py, checkpoint.py, writer.py, web\
  scripts\     check_env, build_strata, run_*, bench_*, pick, gate_ram, auto_tune
  logs\        run and window-ladder logs
```

## Long context

Working points: 16k–48k with q4_0 KV for both engines, 64k verified (Strata 33.4,
llama 30.2/21.9); MTP at 64k does not pay off. Full tables — `docs\long-context.md`,
`docs\strata-context-window.md`.

## Measurement scripts

| File | What it does |
| --- | --- |
| `scripts/live_strata.py` | one live Strata run of a profile: pp/tg/TTFT, port and prompt size as arguments |
| `scripts/grid_sweep.py` | one parameter-sweep point: starts serve with overrides (`--set --att-mb=64`), prints pp/tg as one JSON line |
| `scripts/needle_160k_256k.py` | needle series on the 160k/256k windows, counts full/number hits from JSONL |

FA profiles: env `STRATA_Q36_FA_LAYER=all` and `STRATA_Q36_SUPER_CHUNK=4` live in the JSON
profiles (`config/strata-*-super-main-fa.json` and others) and reach the engine via `cfg["env"]`.

## Licenses

Strata and llama.cpp — MIT; gpu-unlock — GPL-2.0; Qwen3.6 — Alibaba license; quants — their
Hugging Face authors. Third-party research clones (ik_llama.cpp, KoboldCpp, llamafile) were
removed as unnecessary: our engine is faster and modified.
