#!/usr/bin/env python3
"""Раунд 6: собирает pr-publication-kit.md — валидные JSON-payloads PR, issues EN, чек-лист, не-публикуем."""
import json
import pathlib

OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-05_session/pr-publication-kit.md")

oom_body = """## Problem and result

A failed cudaMalloc in the q36 engine (place_experts) printed only "out of memory" with a line number, so the user could not tell whether to shrink the context, MTP, the slot count, the reserve or the quant. After this change every expert-buffer and staging allocation failure prints the buffer's need/free MiB and the launch parameters (ctx, chunk/tmax, top_k, n_embd), and the returned error string carries need/free too. A successful load is unchanged.

## Related discussion

This fix previously went out as PR #5044 (bahooo22). #5044 was closed as superseded, but only its serve part landed upstream (b3c63386); the q36 OOM diagnostic did NOT land in upstream/main (verified: git merge-base --is-ancestor 2e1c2a04 54828c7e is false, and git grep alloc_vram 54828c7e -- src/qwen35/q36_engine.cu is empty; 2e1c2a04 is a local fork commit). This PR carries the q36 diagnostic alone. Tracking issue: <ISSUE_URL>.

## Approach

alloc_vram is hoisted above the expert-placement loop and wraps every device allocation that can OOM there: L.blobs (all-in-VRAM and per-layer slots), H.slot_of_d, E.ecpu, E.d_miss, and the two prompt staging buffers E.stage[0]/E.stage[1]. Diagnostic only: no allocation size, placement or control-flow change; the error text is built once at the failure site.

## Validation

**Passed:**
- Build (CUDA, sm_86), revision <SHA>: cmake -S . -B build -G Ninja -DSTRATA_ENABLE_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=86; cmake --build build --target strata-q36 -j; ctest --test-dir build --output-on-failure.
- OOM smoke, KAT Q5_K_S, 80k, q4_0 KV, --mtp 0, 8 GiB: the line reads "prompt staging (E.stage[1]) allocation failed: need 528.0 MiB, free 1260.0 MiB (ctx 81920, chunk 512, top_k 8, n_embd 2048)"; with --vram-reserve-mib 1200 the engine starts (9 slots, 1.03 GiB staging).
- A normal load prints no new lines and serves as before.

**Failed:** none observed.

**Not run:** HIP, SYCL, Metal and CPU-only builds; other models. Draft until the touched backends are built or targeted help is requested.

## Limits

The message text is the whole change; it does not recover from an OOM or change the placement decision."""

fa_body = """## Problem and result

The q36 prompt attention went through cuBLAS: about 45,000 launches on a 96k prompt and an attention-score buffer for the whole prompt; that branch cost 61.5 s of the 103.2 s prompt (super-chunk N=4). After the change the 10 attention layers of the KAT geometry run one mma kernel per layer per chunk: no score buffer, online softmax in exp2, causality as a parameter (j <= p0+i), K/V in fp16. At 96k, N=4, KAT IQ4_XS, q4_0 KV: prompt 1341.1 tok/s against 1019.1 without FA (+31.6 %), attention 61,543 -> 40,946 ms (-33 %), GDN and MoE untouched. Opt-in (STRATA_Q36_FA_LAYER, default -1 = cuBLAS) because fp16 K/V changes the summation order.

## Related discussion

CUDA prompt flash attention for q36 had no dedicated issue; the nearest is the HIP analogue #3482 (Q4_0-KV prompt attention on RDNA4 matrix cores). Tracking issue: <ISSUE_URL>. Design and pilot gates are in docs/research/fa-attention.md (EN/RU), included in this PR. Scope agreement requested before merge (feature, new kernel).

## Approach

- src/qwen35/q36_fa.cuh (+425): k_fa_prefill on mma.m16n8k16, tile Cfg<Qs,Slice> (4x32/8x32/4x64/8x64); K and V share the staging buffer (41,216/65,536/64,256/94,720 B); 4x32 gives 2 blocks/SM on GA104.
- src/qwen35/q36_engine.cu (+75): the hook in the prompt attention branch; STRATA_Q36_FA_LAYER (-1 off, a layer index, all), STRATA_Q36_FA_TILE, STRATA_Q36_FA_LOG, STRATA_Q36_FA_CHECK (rerun cuBLAS on the FA layer and compare per head).
- docs/research/fa-attention.md (+46) and .ru.md (+45).
- The cuBLAS branch stays the fallback for another geometry, KV type or a failed launch; nothing removed.

## Validation

**Passed** (revision <SHA>, Windows 11, CUDA 13.3, sm_86, RTX 3060 Ti 8 GiB):
- G1 (layer 3, T=2048 and two T=9): FA against cuBLAS, cos 1.000000, max_abs 8.1e-4...1.2e-3 against a 2e-3 tolerance.
- G2 (4k, FA all, production path without FA_CHECK): greedy generation 8/8 equal to base, argmax 8/8; fc_rc=1 (summation order changed, expected).
- G3 (96k, N=4, FA all): 1341.1 tok/s against 1019.1, tg 15.2 against 15.4; profile attention 61,543 -> 40,946 ms.
- G4 (tile sweep): 4x32 best; 8x32/8x64 slower (one block per SM).

**Failed:** none observed. The 8x16/Q-ldg/qdouble/qregs variants were rejected in the pilot and are not part of this PR.

**Not run:** HIP, SYCL, Metal; other geometries (kernel runs only for H=16, HKV=2, HD=256, sm_80+); a bit-exact comparison (impossible by design with fp16 K/V). Draft until backends are covered.

## Limits

The pilot covers the KAT geometry only; another geometry keeps the cuBLAS branch. fp16 K/V means the output differs from cuBLAS in the last bits (cos 1.0, max_abs within 2e-3)."""

super_body = """## Problem and result

On a hybrid placement the prompt is read chunk by chunk; every chunk walks all layers and reloads each layer's experts over PCIe. On a 96k prompt, N=1 spent 8.7 s in expert H2D copies and 14.6 s in MMQ out of 103.2 s. After the change the prefill is layer-major: a layer runs over N sub-chunks (2048 tokens each) while its experts are staged once. At 96k, KAT IQ4_XS, q4_0 KV, super N=4 against N=1: 1024.0 tok/s against 800.9 (+27.9 %), TTFT -23.5 s, slots 19 -> 17; MoE 49.5 -> 23.3 s. 64k +25 %, 128k +21 %, HauhauCS IQ4_XS +22 %. STRATA_Q36_SUPER_CHUNK=4 enables it; N=1 is the old path and is bit-identical.

## Related discussion

Design, measurements and limits: docs/research/super-chunk.md (EN/RU), included in this PR. The review findings (stream_base only with an active stream, cap N <= 8, MTP accounting, the residual-x fix) are part of this PR. Tracking issue: <ISSUE_URL>. Scope agreement requested (feature).

## Approach

- forward_super: a layer runs over the super-chunk; per-chunk buffers keep their tmax size, xsuper/hsuper hold T*N rows.
- The critical fix: forward_super wrote embeddings into xsuper but did not fill the residual x; layer() does x += mixer(h) in place, so the first sub-chunk mixed another sub-chunk's residual (garbage on any text longer than 2048, needle 0/6). Two copies around the layer (x <- xsuper[off], xsuper[off] <- x) plus the hmain update fix it; at N=1 the path is bit-identical.
- The expert stream starts only when active (main_hybrid && use_mmq && lhy(l)); cap N <= 8 (32 MiB per 2048-token chunk); the price is logged at start.

## Validation

**Passed** (revision <SHA>, Windows 11, CUDA 13.3, sm_86, RTX 3060 Ti 8 GiB):
- N=1 against base: bit-identical (SHA and decode); 4k state dump of S/conv of all 30 GDN layers, hlast and KV: same SHA, cos 1.000000.
- 96k: N=1 800.9 pp / 16.7 tg, N=4 1024.0 / 17.2 (+27.9 %), TTFT 108.9 -> 85.4 s; 64k +25 %, 128k +21 %, HauhauCS +22 %.
- Decode step 1 after N=4: two N=4 runs identical (max_abs 0.0); N=1 vs N=4 differs at step 1 by max_abs 0.181-0.231 with the same argmax (different summation order, not a state defect).

**Failed:** none observed.

**Not run:** HIP, SYCL, Metal; models other than KAT and HauhauCS IQ4_XS; a formal unit test (the bit-exact check is a manual state dump). Draft until backends are covered.

## Limits

N is capped at 8; larger N needs more VRAM for xsuper/hsuper and is not measured. A cancelled request stops at a sub-chunk boundary rather than immediately."""

llama_body = """## Overview

Adds an optional dedicated upload stream for expert H2D copies in the CUDA backend (GGML_CUDA_UPLOAD_STREAM=1) and an optional number of scheduler copies of an input tensor (GGML_SCHED_COPIES), plus a GGML_MOE_TRACE counter of uploaded/cached bytes per node. The first upload-ring version did not track the events of copies still in flight, so a later upload could overwrite a ring slot the compute stream had not consumed; the fix records the event of every copy and waits for the slot's previous event before reuse, and the destructor destroys the stream and the 64 events. No speed-up is claimed: on KAT IQ4_XS (q4_0 KV, -ub 8192, ncmoe 30) at 96k and 128k the prompt speed and the answer SHA are the same with the variable off and on; this is diagnostic infrastructure for H2D overlap work. The default path is unchanged.

## Additional information

Files: ggml/src/ggml-cuda/ggml-cuda.cu (upload stream + ring + per-copy event wait), ggml/src/ggml-cuda/common.cuh (context fields), ggml/src/ggml-backend.cpp (GGML_SCHED_COPIES), src/llama-context.cpp (GGML_MOE_TRACE uploaded/cached bytes). Validation: 96k 987.3/23.3 off vs 985.9/23.2 on, 128k 979.3/23.5 off vs 986.7/23.8 on, answer SHA a672c953 identical; repeat after rebase onto origin/master same. Regression test tests/test-cuda-upload-stream.cpp (255 copies > ring 64, checksum each iteration, 100 create/destroy leak probe) fails without the event wait and passes with it. Not run: full CI matrix, HIP/SYCL/Metal/Vulkan; draft until ci/run.sh and test-backend-ops are green.

## Requirements

- I have read and agree with the contributing guidelines.
- AI usage disclosure: YES — AI assisted with code analysis and draft text; the contributor reviewed every line and is responsible for the change. (NOTE: per the AI Usage Policy the PR description must be written/reviewed by a human; this body is a draft for the contributor to finalize.)"""

prs = [
    ("PR 1 — OOM-диагностика (Niko1221/Strata)", {
        "title": "[Engine] q36: report need/free MiB on expert-buffer and staging OOM",
        "body": oom_body, "head": "bahooo22:pr-serve-oom-mib", "base": "main", "draft": True}),
    ("PR 2 — FA prompt (Niko1221/Strata)", {
        "title": "[Engine] q36: flash attention on mma.m16n8k16 for the prompt (fp16 K/V)",
        "body": fa_body, "head": "bahooo22:pr-fa-mma", "base": "main", "draft": True}),
    ("PR 3 — super-chunk (Niko1221/Strata)", {
        "title": "[Engine] q36: layer-major prompt prefill stages a layer's experts once per N chunks",
        "body": super_body, "head": "bahooo22:pr-super-chunk", "base": "main", "draft": True}),
    ("PR 4 — upload stream (ggml-org/llama.cpp)", {
        "title": "llama : upload expert copies on a separate stream with an event-lifetime fix",
        "body": llama_body, "head": "bahooo22:pr-h2d-event-lifetime", "base": "master", "draft": True}),
]

issues = [
    ("Issue A — OOM-диагностика", {
        "title": "[Engine] q36: report need/free MiB on expert-buffer and staging OOM",
        "body": "Problem: a failed cudaMalloc in the q36 engine (place_experts) prints only \"out of memory\" with a line number; the user cannot tell whether to shrink context, MTP, slots, reserve or quant.\nEnvironment: RTX 3060 Ti 8 GiB, Windows 11, CUDA 13.3, sm_86; KAT Q5_K_S, 80k, q4_0 KV, --mtp 0.\nReproduce: load with --vram-reserve-mib 6000 so staging does not fit.\nExpected: the error names the buffer and prints need/free MiB plus ctx/chunk/top_k/n_embd.\nActual: \"out of memory: cudaMalloc failed\", no sizes.\nProposal: wrap every device allocation in place_experts (L.blobs, H.slot_of_d, E.ecpu, E.d_miss, E.stage[0/1]) with one alloc_vram helper; diagnostic only.\nRelated: PR #5044 was closed as superseded, but only its serve part (b3c63386) landed upstream; the q36 diagnostic did not. Carried alone by PR <PR_URL> (branch pr-serve-oom-mib).",
        "labels": ["bug"]}),
    ("Issue B — CUDA prompt-FA", {
        "title": "[Engine] q36: flash attention for the prompt",
        "body": "Problem: q36 prompt attention runs through cuBLAS — about 45,000 launches on a 96k prompt and a score buffer for the whole prompt; 61.5 s of the 103.2 s prompt (super-chunk N=4).\nProposal: one mma.m16n8k16 kernel per attention layer per chunk (k_fa_prefill), tile 4x32, online softmax in exp2, causality j <= p0+i, K/V in fp16; opt-in via STRATA_Q36_FA_LAYER (default -1 = cuBLAS fallback).\nTradeoff: fp16 K/V changes summation order (not bit-identical); cuBLAS stays for other geometries/KV types.\nPilot (KAT geometry H=16, HKV=2, HD=256, sm_80+): +31.6 % pp at 96k, attention 61,543 -> 40,946 ms, G1 cos 1.000000 / max_abs <= 1.2e-3.\nRelated: #3482 is the HIP analogue (Q4_0-KV prompt attention on RDNA4 matrix cores); a follow-up FA-q4_0 relates to #5069 (qwen35moe KV quantization).\nScope agreement requested before the PR (feature, new kernel). Carried by PR <PR_URL> (branch pr-fa-mma).",
        "labels": ["enhancement"]}),
]

parts = []
parts.append("# Публикационный комплект PR (раунд 6)\n")
parts.append("07.11.2026. Read-only + готовые тексты; без сборок/GPU/git-записи. JSON-payloads валидны "
             "(сгенерированы `glm/scripts/build_publication_kit.py`, `json.dumps`). Плейсхолдеры только "
             "`<SHA>` (revision сборки), `<ISSUE_URL>`/`<PR_URL>` (проставляются после создания).\n")
parts.append("**Поправка по #5044 учтена:** `2e1c2a04` — локальный коммит форка (engine main 27101229), "
             "в `upstream/main 54828c7e` его НЕТ (`merge-base --is-ancestor` → false; `git grep alloc_vram "
             "54828c7e -- src/qwen35/q36_engine.cu` → пусто). В upstream вошёл только `b3c63386` (serve-часть). "
             "OOM-фикс НЕ влит — PR нужен; формулировка Related discussion исправлена во всех текстах.\n")

parts.append("## 1. Проверка веток (git diff --stat base..branch)\n")
parts.append("| Ветка | HEAD | База | Файлы | Мусор |")
parts.append("| --- | --- | --- | --- | --- |")
parts.append("| pr-serve-oom-mib | e74ccf1e | upstream/main 54828c7e | q36_engine.cu +25/−7 | нет |")
parts.append("| pr-fa-mma | 04d13e7a | 54828c7e | fa-attention.md +46, .ru.md +45, q36_engine.cu +75, q36_fa.cuh +425 (+591) | нет |")
parts.append("| pr-super-chunk | f4324e03 | 54828c7e | super-chunk.md +117, .ru.md +112, q36_engine.cu +116/−2 (+342/−3) | нет; docs теперь включены |")
parts.append("| pr-h2d-event-lifetime | 97301c53e | origin/master 31424b7cf | ggml-backend.cpp +9, common.cuh +9, ggml-cuda.cu +42/−1, llama-context.cpp +11 (+70/−1) | нет; trace_bytes исправлен коммитом 97301c53e |")
parts.append("\nВсе ветки содержат только ожидаемые файлы. engine PR: head `bahooo22:<ветка>`, base `main`; "
             "llama PR: head `bahooo22:pr-h2d-event-lifetime`, base `master`.\n")

parts.append("## 2. JSON-payloads для GitHub REST (POST /repos/{owner}/{repo}/pulls)\n")
for name, payload in prs:
    parts.append(f"### {name}\n")
    parts.append("```json")
    parts.append(json.dumps(payload, ensure_ascii=False, indent=2))
    parts.append("```\n")

parts.append("## 3. Тексты новых issues (EN, POST /repos/Niko1221/Strata/issues)\n")
parts.append("Labels выбраны из реально существующих (`GET /labels`): Strata — `bug`, `enhancement`, "
             "`documentation`, `question`, `good first issue`, `help wanted`, `needs-format`, `invalid`, "
             "`wontfix`, `duplicate`, `accessibility`.\n")
for name, payload in issues:
    parts.append(f"### {name}\n")
    parts.append("```json")
    parts.append(json.dumps(payload, ensure_ascii=False, indent=2))
    parts.append("```\n")

parts.append("""## 4. Чек-лист публикации (по шагам)

| Шаг | Действие | Команда/инструмент | Кто |
| ---: | --- | --- | --- |
| 1 | Push веток в форк bahooo22 | `git push fork pr-serve-oom-mib pr-fa-mma pr-super-chunk` (engine); `git push fork pr-h2d-event-lifetime` (llama) | пользователь |
| 2 | Создать issues A и B | `POST /repos/Niko1221/Strata/issues` (payload §3); записать номера | пользователь |
| 3 | Подставить `<ISSUE_URL>` в body PR 1 и PR 2 | отредактировать payload | пользователь |
| 4 | Создать PR (draft) | `POST /repos/Niko1221/Strata/pulls` (PR 1–3), `POST /repos/ggml-org/llama.cpp/pulls` (PR 4) | пользователь |
| 5 | Привязка PR ↔ issue | в body PR ссылка на issue; для OOM — «Carries the q36 part of #5044»; «Closes #N» только если фикс закрывает issue | пользователь |
| 6 | Проверить CI/линтеры | engine: `ctest --test-dir build`; llama: `GG_BUILD_CUDA=1 bash ci/run.sh`, `test-backend-ops`, `test-cuda-upload-stream` | пользователь |
| 7 | Снять draft после зелёных бэкендов | `PATCH /repos/{owner}/{repo}/pulls/{n}` `{"draft": false}`; запросить targeted help по HIP/SYCL если нет стенда | пользователь |
| 8 | Ответ ревьюеру | объяснить каждую строку (AI policy); для llama — подтвердить human-reviewed description; при запросе изменений — обновлять тот же PR, не открывать конкурирующий | пользователь |

Важно: push и создание PR/issues — git-запись и внешние действия; их выполняет пользователь, не агент.
Для llama PR description финализирует человек (AI Usage Policy п.5 запрещает AI-посты).

## 5. Что НЕ публикуем (одной строкой каждое)

| Кандидат | Причина |
| --- | --- |
| FA по q4_0 KV | go условно, но не проверен компиляцией/G1; патч-набросок есть, PR преждевременен |
| MTP 3–5 драфтов | не мерено (только 0/2); оценка tg без замера, риск accept/CPU |
| super N=8 | 3.8 % < порога 4 % + риск слотов/tg |
| GDN RG=8 | 3 % < 4 % и дрейф состояния G3 (S до 1.49) |
| Large pages арены | 0 % — измерено (Strata #5238), не даёт выигрыша |
| CPU-пул «только miss» | <1 % (miss≈93 %, копии малы), риск индексации |
| Улучшения ggml для Страты | no-go: ≤0.7 % pp, 0 % tg; рычаги Страты выше уровня ggml |
| Окно 256k | отменено по времени (88 мин на промпт), в роли не используется |
| #5044 как есть | закрыт superseded; serve-часть уже в upstream (b3c63386) — публикуем только q36-часть отдельно |
| Варианты FA 8x16/Q-ldg/qdouble/qregs | отклонены в пилоте (bank conflicts/гонка/ниже контроля), в PR не входят |

## 6. Первичники

- Ветки/diff: `git diff --stat 54828c7e..pr-*` (engine-pr), `origin/master..pr-h2d-event-lifetime` (llama-pr).
- Поправка #5044: `git merge-base --is-ancestor 2e1c2a04 54828c7e` → false; `git grep alloc_vram 54828c7e` → пусто.
- Labels: `GET /repos/Niko1221/Strata/labels`, `GET /repos/ggml-org/llama.cpp/labels` (`github-labels.json`).
- #5044: `GET /repos/Niko1221/Strata/pulls/5044` (`github-pr5044.json`); комментарий «closing as superseded».
- AI policy llama: <https://github.com/ggml-org/llama.cpp/blob/master/CONTRIBUTING.md> (п.5).
- related: #3482 <https://github.com/Niko1221/Strata/pull/3482>, #5069 <https://github.com/Niko1221/Strata/issues/5069>, #5238 <https://github.com/Niko1221/Strata/issues/5238>.

Дерево проекта и git-записи не тронуты; создан только этот файл и скрипт `build_publication_kit.py`.
""")

OUT.write_text("\n".join(parts), encoding="utf-8", newline="\n")
print(f"written: {OUT}")
# self-check: payloads are valid JSON
for _, p in prs + issues:
    json.loads(json.dumps(p))
print("JSON payloads valid")