#!/usr/bin/env python3
"""Досъёмка базовых фрагментов, нужных для точных hunks пакета правок:
помощники env в head PR ggml-cuda.cu, хвост tests/CMakeLists.txt head PR, секция CUDA в docs/build.md,
функция ggml_add_backend_library, define в vendors/hip.h и musa.h, поля fa_* и строки шапки q36_fa.cuh.

Только чтение локальных дампов и HTTP GET. Без компиляции и без GPU.
"""

import os
import re
import urllib.request

TMP = r"E:\tmp"
MASTER = r"E:\tmp\llama-clean"
OUT = r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session\pr-patch-bases-2026-11-08.md"
UA = {"User-Agent": "strata-pr-review"}
LLAMA_REPO = "bahooo22/llama.cpp"
LLAMA_BRANCH = "pr-h2d-event-lifetime"
STRATA_REPO = "bahooo22/Strata"
STRATA_BRANCH = "pr-fa-mma"

out = []


def emit(text=""):
    out.append(text)


def lines_of(path):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read().splitlines()


def show(path, lo, hi, tag):
    emit("### %s -> `%s` строки %d-%d" % (tag, path, lo, hi))
    rows = lines_of(path)
    emit("- всего строк в файле: %d" % len(rows))
    for i in range(max(1, lo) - 1, min(len(rows), hi)):
        emit("  %5d | %s" % (i + 1, rows[i].rstrip()[:170]))
    emit()


def hits(path, pattern):
    rx = re.compile(pattern)
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return [(i, ln.rstrip("\n")) for i, ln in enumerate(fh, 1) if rx.search(ln)]


def get(url):
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, resp.read()
    except Exception as exc:  # noqa: BLE001
        return getattr(exc, "code", 0), str(exc).encode()


def fetch_to(url, local):
    st, body = get(url)
    if st == 200:
        with open(local, "wb") as fh:
            fh.write(body)
    return st, body


emit("# Базовые фрагменты для hunks пакета правок (снимок 2026-11-08, только чтение)")
emit()

CU = os.path.join(TMP, "dump-ggml_src_ggml-cuda_ggml-cuda.cu")
emit("## 1. head PR `ggml/src/ggml-cuda/ggml-cuda.cu`")
emit("- всего строк: %d" % len(lines_of(CU)))
for pat, label in ((r"ggml_cuda_env_flag|ggml_cuda_env_int|ggml_cuda_env_set", "помощники env"),
                   (r"GGML_CUDA_UPLOAD_STREAM", "наш флаг"),
                   (r"static bool ggml_cuda_[a-z_]+\(\)", "аксессоры-идиома")):
    rows = hits(CU, pat)
    emit("- `%s`: %d совпадений" % (label, len(rows)))
    for i, ln in rows[:20]:
        emit("    %5d | %s" % (i, ln.strip()[:150]))
emit()
show(CU, 138, 200, "помощники env (head PR)")
show(CU, 2900, 2916, "call site флага (head PR)")

TCM = os.path.join(TMP, "dump-tests_CMakeLists.txt")
emit("## 2. head PR `tests/CMakeLists.txt`")
rows = lines_of(TCM)
emit("- всего строк: %d" % len(rows))
for pat in (r"GGML_CUDA", r"LABEL", r"llama_build|llama_test"):
    hh = hits(TCM, pat)
    emit("- `%s`: %d совпадений" % (pat, len(hh)))
    for i, ln in hh[:8]:
        emit("    %5d | %s" % (i, ln.strip()[:150]))
show(TCM, 1, 45, "хелперы master в base PR")
show(TCM, len(rows) - 14, len(rows), "хвост base PR")

GB = os.path.join(MASTER, "ggml", "src", "CMakeLists.txt")
show(GB, 375, 440, "ggml_add_backend_library (база llama-clean 3cf03257f)")

for rel in ("docs/build.md", "ggml/src/ggml-cuda/vendors/hip.h", "ggml/src/ggml-cuda/vendors/musa.h",
            "tests/CMakeLists.txt"):
    local = os.path.join(TMP, "cmp-ll-" + rel.replace("/", "_"))
    st, body = fetch_to("https://raw.githubusercontent.com/%s/%s/%s" % (LLAMA_REPO, LLAMA_BRANCH, rel), local)
    emit("- `%s` из %s/%s: HTTP %d, %d байт" % (rel, LLAMA_REPO, LLAMA_BRANCH, st, len(body)))
emit()

BD = os.path.join(TMP, "cmp-ll-docs_build.md")
if os.path.isfile(BD):
    emit("## 3. `docs/build.md` head PR: где живут GGML_CUDA_* переменные")
    hh = hits(BD, r"GGML_CUDA_[A-Z_]+|^#+ .*CUDA")
    emit("- совпадений: %d" % len(hh))
    for i, ln in hh[:25]:
        emit("    %5d | %s" % (i, ln.strip()[:150]))
    if hh:
        first = hh[0][0]
        show(BD, max(1, first - 6), first + 22, "контекст первой env-строки")

emit("## 4. vendors: что уже определено (для оценки риска HIP/MUSA-сборок)")
for name, pat in (("hip.h", r"NotReady|EventQuery"), ("musa.h", r"NotReady|EventQuery")):
    p = os.path.join(TMP, "cmp-ll-ggml_src_ggml-cuda_vendors_" + name)
    if not os.path.isfile(p):
        emit("- %s: файла нет в загрузке" % name)
        continue
    hh = hits(p, pat)
    tot = len(lines_of(p))
    emit("- %s: %d строк, совпадений `%s`: %d" % (name, tot, pat, len(hh)))
    for i, ln in hh:
        emit("    %5d | %s" % (i, ln.strip()[:150]))
emit()

ENG = os.path.join(TMP, "wire-bahooo22_Strata-pr-fa-mma-src_qwen35_q36_engine.cu")
FA = os.path.join(TMP, "cmp-src_qwen35_q36_fa.cuh")
emit("## 5. Strata pr-fa-mma: поля fa_*, getenv-строки и шапка q36_fa.cuh")
emit("- всего строк движок: %d, q36_fa.cuh: %d" % (len(lines_of(ENG)), len(lines_of(FA))))
for pat in (r"fa_layer|fa_tile|fa_check|fa_log", r"STRATA_Q36_FA_", r'#include "q36_fa.cuh"'):
    hh = hits(ENG, pat)
    emit("- движок `%s`: %d совпадений" % (pat, len(hh)))
    for i, ln in hh[:12]:
        emit("    %5d | %s" % (i, ln.strip()[:150]))
hh = hits(FA, r"q36_engine\.cu:[0-9]|k_kv_f16|CMakeLists\.txt:[0-9]|qsa_prompt_attn|prep2/|NOT IN ANY BUILD|mma\.cuh")
emit("- шапка q36_fa.cuh: %d совпадений по якорям/утверждениям" % len(hh))
for i, ln in hh:
    emit("    %5d | %s" % (i, ln.strip()[:170]))
decl = [i for i, ln in enumerate(lines_of(ENG), 1) if re.search(r"\b(fa_layer|fa_tile|fa_check)\b.*(=|;)", ln)]
emit("- строки-объявления/инициализации fa_*: %s" % decl[:20])
if decl:
    show(ENG, max(1, decl[0] - 8), decl[0] + 10, "контекст первой пометки fa_*")

with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
    fh.write("\n".join(out) + "\n")
print("written", OUT, len("\n".join(out).encode("utf-8")), "bytes payload")
