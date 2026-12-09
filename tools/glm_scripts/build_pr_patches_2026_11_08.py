#!/usr/bin/env python3
"""Сборка пакета правок для PR llama #31850 и Strata #5467 и проверка применимости.

Вход - дампы head-версий файлов в E:\\tmp. На выходе - патчи, отчёт о якорях и numstat.
Компиляции и GPU-прогонов нет: только текстовые правки и git apply --check в scratch-дереве.
"""

import difflib
import os
import re
import shutil
import subprocess
import urllib.request

TMP = r"E:\tmp"
SESS = r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session"
PATCH_DIR = os.path.join(SESS, "patches")
# PBP_* позволяют пересобрать тот же пакет против другой базы (например, после rebase на tip master):
# PBP_LLAMA_DIR - каталог дампов llama, PBP_REF - ref для заголовков публичного API,
# PBP_SUFFIX - суффикс имён патчей, отчёта и scratch-деревьев, чтобы не затирать прежний прогон.
LLAMA_DIR = os.environ.get("PBP_LLAMA_DIR", TMP)
PBP_REF = os.environ.get("PBP_REF", "pr-h2d-event-lifetime")
PBP_API_REPO = os.environ.get("PBP_API_REPO", "bahooo22/llama.cpp")
SFX = os.environ.get("PBP_SUFFIX", "")
REPORT = os.path.join(SESS, "pr-patch-build-report-2026-11-08%s.md" % SFX)
UA = {"User-Agent": "strata-pr-review"}

LL_BASE = r"bahooo22-llama-pr-h2d-event-lifetime"
STR_BASE = r"bahooo22-strata-pr-fa-mma"

# Класс иероглифов задан escape-записью: литеральные символы в этом файле ловит собственная мера leakcheck.
CJK_RX = "[\\u4e00-\\u9fff]"

log = []


def emit(text=""):
    log.append(text)


def load(path):
    with open(path, "r", encoding="utf-8", newline="") as fh:
        return fh.read()


def save(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def first_line(path, pattern, what):
    rx = re.compile(pattern)
    rows = load(path).splitlines()
    for i, ln in enumerate(rows, 1):
        if rx.search(ln):
            emit("  якорь `%s` = %s:%d | %s" % (what, os.path.basename(path), i, ln.strip()[:110]))
            return i, ln
    raise AssertionError("не найден якорь %s в %s" % (what, path))


def line_after(text, start, pattern, what):
    """Номер первой строки после start, подходящей под шаблон (1-based, как в редакторе)."""
    rx = re.compile(pattern)
    rows = text.splitlines()
    for i in range(start, len(rows)):
        if rx.search(rows[i]):
            return i + 1
    raise AssertionError("после строки %d не найден якорь %s" % (start, what))


def sub_once(text, old, new, tag):
    n = text.count(old)
    if n != 1:
        raise AssertionError("замена `%s`: вхождение встречается %d раз, ожидался 1" % (tag, n))
    return text.replace(old, new, 1)


def diff(a_path, b_path, before, after):
    rows = difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
                                fromfile=a_path, tofile=b_path, n=3)
    out = []
    for ln in rows:
        if ln.endswith("\n"):
            out.append(ln[:-1])
        else:
            out.append(ln)
    return "\n".join(out) + ("\n" if out else "")


def numstat(before, after):
    add = rem = 0
    for ln in diff("a", "b", before, after).splitlines():
        if ln.startswith("+") and not ln.startswith("+++"):
            add += 1
        elif ln.startswith("-") and not ln.startswith("---"):
            rem += 1
    return add, rem


# ------------------------------------------------------------------ llama: база head PR
DUMP = {
    "ggml/src/ggml-cuda/ggml-cuda.cu": os.path.join(LLAMA_DIR, "dump-ggml_src_ggml-cuda_ggml-cuda.cu"),
    "ggml/src/ggml-backend.cpp": os.path.join(LLAMA_DIR, "dump-ggml_src_ggml-backend.cpp"),
    "src/llama-context.cpp": os.path.join(LLAMA_DIR, "dump-src_llama-context.cpp"),
    "tests/CMakeLists.txt": os.path.join(LLAMA_DIR, "dump-tests_CMakeLists.txt"),
    "tests/test-cuda-upload-stream.cpp": os.path.join(LLAMA_DIR, "dump-tests_test-cuda-upload-stream.cpp"),
    "docs/build.md": os.path.join(LLAMA_DIR, "cmp-ll-docs_build.md"),
}

emit("# Сборка пакета правок PR (2026-11-08)")
emit()
emit("## 1. Проверка базовых дампов (head PR)")
for rel, p in DUMP.items():
    txt = load(p)
    emit("- `%s`: %d строк, %d байт" % (rel, len(txt.splitlines()), len(txt.encode("utf-8"))))
emit()

# ------------------------------------------------------------------ llama: правки
CUDA = load(DUMP["ggml/src/ggml-cuda/ggml-cuda.cu"])
BACKEND = load(DUMP["ggml/src/ggml-backend.cpp"])
CTX = load(DUMP["src/llama-context.cpp"])
TCM = load(DUMP["tests/CMakeLists.txt"])
TEST = load(DUMP["tests/test-cuda-upload-stream.cpp"])
BUILD = load(DUMP["docs/build.md"])

emit("## 2. llama: что меняется и где")
acces = CUDA.count("static bool ggml_cuda_env_flag(const char * name) {")
emit("- помощник `ggml_cuda_env_flag` в базе PR: %d определение" % acces)
if acces != 1:
    raise AssertionError("в базе PR нет ожидаемого помощника env")

cuda_new = sub_once(
    CUDA,
    "static int ggml_cuda_op_offload_min_batch() {\n"
    "    static const int min_batch = ggml_cuda_env_int(\"GGML_OP_OFFLOAD_MIN_BATCH\", 32);\n"
    "    return min_batch;\n"
    "}\n",
    "static int ggml_cuda_op_offload_min_batch() {\n"
    "    static const int min_batch = ggml_cuda_env_int(\"GGML_OP_OFFLOAD_MIN_BATCH\", 32);\n"
    "    return min_batch;\n"
    "}\n"
    "\n"
    "static bool ggml_cuda_upload_stream_enabled() {\n"
    "    static const bool enabled = ggml_cuda_env_flag(\"GGML_CUDA_UPLOAD_STREAM\");\n"
    "    return enabled;\n"
    "}\n",
    "аксессор upload stream",
)
cuda_new = sub_once(
    cuda_new,
    "    static const bool upload_stream = std::getenv(\"GGML_CUDA_UPLOAD_STREAM\") != nullptr;\n"
    "    if (!upload_stream) {\n",
    "    if (!ggml_cuda_upload_stream_enabled()) {\n",
    "call site флага",
)

backend_new = sub_once(
    BACKEND,
    "    sched->n_copies = parallel ? GGML_SCHED_MAX_COPIES : 1;\n"
    "    // allow 2+ staging copies on a single device; with per-copy events this overlaps\n"
    "    // the upload of the next graph with the compute of the current one\n"
    "    if (!parallel) {\n"
    "        static const int sched_copies = []() {\n"
    "            const char * env = getenv(\"GGML_SCHED_COPIES\");\n"
    "            return env ? std::atoi(env) : 1;\n"
    "        }();\n"
    "        sched->n_copies = std::max(1, std::min((int) GGML_SCHED_MAX_COPIES, sched_copies));\n"
    "    }\n",
    "    sched->n_copies = parallel ? GGML_SCHED_MAX_COPIES : 1;\n",
    "GGML_SCHED_COPIES",
)

ctx_new = sub_once(
    CTX,
    "    // GGML_MOE_TRACE: H2D bytes copied for this node (cached experts are D2D and not counted)\n"
    "    static const bool moe_trace = std::getenv(\"GGML_MOE_TRACE\") != nullptr;\n"
    "    size_t trace_bytes = 0;\n"
    "    size_t trace_cached = 0;\n"
    "    // group consecutive experts and copy them together\n",
    "    // group consecutive experts and copy them together\n",
    "moe-trace шапка",
)
ctx_new = sub_once(
    ctx_new,
    "            trace_cached += (size_t) n * expert_size;\n"
    "            if (next < e) {\n"
    "                ggml_backend_tensor_set_async(backend, dst, (const uint8_t *) src->data + next*expert_size, next*expert_size, (e - next)*expert_size);\n"
    "                trace_bytes += (size_t) (e - next) * expert_size;\n"
    "            }\n",
    "            if (next < e) {\n"
    "                ggml_backend_tensor_set_async(backend, dst, (const uint8_t *) src->data + next*expert_size, next*expert_size, (e - next)*expert_size);\n"
    "            }\n",
    "moe-trace внутри цикла",
)
ctx_new = sub_once(
    ctx_new,
    "            ggml_backend_tensor_set_async(backend, dst, (const uint8_t *) src->data + offset, offset, size);\n"
    "            trace_bytes += size;\n",
    "            ggml_backend_tensor_set_async(backend, dst, (const uint8_t *) src->data + offset, offset, size);\n",
    "moe-trace хвост группы",
)
ctx_new = sub_once(
    ctx_new,
    "    if (moe_trace) {\n"
    "        fprintf(stderr, \"moe-trace: node %p bytes %zu cached %zu\\n\", (const void *) src, trace_bytes, trace_cached);\n"
    "        fflush(stderr);\n"
    "    }\n"
    "    return true;\n",
    "    return true;\n",
    "moe-trace печать",
)

tcm_new = sub_once(
    TCM,
    "if (GGML_CUDA)\n"
    "    llama_build(test-cuda-upload-stream.cpp LINK ggml ggml-cuda)\n"
    "    llama_test(test-cuda-upload-stream NAME test-cuda-upload-stream LABEL cuda)\n"
    "endif()\n",
    "if (GGML_CUDA)\n"
    "    llama_build(test-cuda-upload-stream.cpp LINK ggml)\n"
    "    llama_test(test-cuda-upload-stream NAME test-cuda-upload-stream)\n"
    "endif()\n",
    "блок теста в CMakeLists",
)

# проверка, что тест опирается только на публичный API, который реально есть в базе PR
BACKEND_API = ("ggml_backend_dev_by_type", "ggml_backend_dev_init", "ggml_backend_dev_buffer_type",
               "ggml_backend_alloc_buffer", "ggml_backend_buffer_get_base", "ggml_backend_tensor_alloc",
               "ggml_backend_tensor_set_async", "ggml_backend_tensor_get_async", "ggml_backend_synchronize",
               "ggml_backend_buffer_free", "ggml_backend_free")
CORE_API = ("ggml_init", "ggml_free", "ggml_new_tensor_1d", "ggml_tensor_overhead")
for rel, syms in (("ggml/include/ggml-backend.h", BACKEND_API), ("ggml/include/ggml.h", CORE_API)):
    local = os.path.join(LLAMA_DIR, "cmp-ll-" + rel.replace("/", "_"))
    req = urllib.request.Request(
        "https://raw.githubusercontent.com/%s/%s/%s" % (PBP_API_REPO, PBP_REF, rel), headers=UA)
    with urllib.request.urlopen(req, timeout=60) as resp:
        with open(local, "wb") as fh:
            fh.write(resp.read())
    txt = load(local)
    emit("- `%s`: %d строк, %d байт" % (rel, len(txt.splitlines()), len(txt.encode("utf-8"))))
    for sym in syms:
        n = len(re.findall(r"\b%s\b" % re.escape(sym), txt))
        emit("  `%s`: %d объявлений" % (sym, n))
        if n == 0:
            raise AssertionError("публичный символ %s не найден в %s (база PR)" % (sym, rel))
emit()

TEST_NEW = """// test-cuda-upload-stream.cpp
// Regression test for the CUDA upload-stream event-lifetime fix: with GGML_CUDA_UPLOAD_STREAM=1
// ggml_backend_cuda_set_tensor_async issues the copy on a dedicated stream and the compute stream
// waits on the per-copy event, so a read of the tensor observes the bytes of that copy.
//
// Only the public ggml backend API is used, so the test links against ggml alone and runs on any
// build where the CUDA backend is registered. It sets GGML_CUDA_UPLOAD_STREAM before the first
// copy because the flag is read once per process, and exits 0 with a SKIP line when there is no
// GPU device (a CPU-only or GPU-less runner must not report a failure).
//
// What it catches: the upload runs on up_stream while the read is queued on the compute stream.
// Without the wait on the ring slot the compute stream overtakes the upload and the read returns
// the bytes of an earlier copy. Every input buffer is distinct and ITER exceeds the 64-slot ring,
// so each slot is reused while an earlier copy is still in flight.

#include "ggml.h"
#include "ggml-backend.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

// setenv is absent on MSVC; _putenv_s is the Windows equivalent.
static void set_env(const char * name, const char * value) {
#ifdef _WIN32
    _putenv_s(name, value);
#else
    setenv(name, value, 1);
#endif
}

// byte(i) is injective modulo 256 for the ITER used here, so a stale read of copy j never matches
// the expected byte of copy i.
static unsigned char fill_byte(int i) {
    return (unsigned char) (i * 37 + 11);
}

int main() {
    set_env("GGML_CUDA_UPLOAD_STREAM", "1");

    ggml_backend_dev_t dev = ggml_backend_dev_by_type(GGML_BACKEND_DEVICE_TYPE_GPU);
    if (dev == nullptr) {
        printf("SKIP: no GPU backend device\\n");
        return 0;
    }
    ggml_backend_t backend = ggml_backend_dev_init(dev, nullptr);
    if (backend == nullptr) {
        printf("SKIP: cannot init the GPU backend\\n");
        return 0;
    }

    const size_t N    = 1u << 20; // 1 MiB per copy
    const int    ITER = 128;      // > the 64 upload events: every ring slot is reused while pending
    ggml_backend_buffer_type_t buft = ggml_backend_dev_buffer_type(dev);
    if (buft == nullptr) {
        printf("SKIP: the GPU device has no buffer type\\n");
        ggml_backend_free(backend);
        return 0;
    }

    ggml_backend_buffer_t buf = ggml_backend_alloc_buffer(buft, N);
    if (buf == nullptr) {
        printf("FAIL: buffer alloc\\n");
        ggml_backend_free(backend);
        return 1;
    }

    struct ggml_init_params params = {
        /*.mem_size   =*/ ggml_tensor_overhead() * 2,
        /*.mem_buffer =*/ nullptr,
        /*.no_alloc   =*/ true,
    };
    struct ggml_context * ctx = ggml_init(params);
    struct ggml_tensor * t = ggml_new_tensor_1d(ctx, GGML_TYPE_I8, (int64_t) N);
    ggml_backend_tensor_alloc(buf, t, ggml_backend_buffer_get_base(buf));

    // ITER distinct host buffers on each side: an async copy reads and writes host memory until it
    // completes, so reusing one buffer between iterations would be a race in the test itself.
    std::vector<unsigned char> in((size_t) ITER * N);
    std::vector<unsigned char> out((size_t) ITER * N);

    for (int i = 0; i < ITER; ++i) {
        unsigned char * src = in.data() + (size_t) i * N;
        memset(src, fill_byte(i), N);
        ggml_backend_tensor_set_async(backend, t, src, 0, N);                    // up_stream
        ggml_backend_tensor_get_async(backend, t, out.data() + (size_t) i * N, 0, N); // compute stream
    }
    ggml_backend_synchronize(backend);

    int bad = 0;
    for (int i = 0; i < ITER; ++i) {
        const unsigned char * got = out.data() + (size_t) i * N;
        const unsigned char want = fill_byte(i);
        for (size_t k = 0; k < N; ++k) {
            if (got[k] != want) {
                printf("FAIL: copy %d read 0x%02x at %zu, expected 0x%02x (the compute stream "
                       "overtook the upload or a ring slot was reused early)\\n", i, got[k], k, want);
                ++bad;
                break;
            }
        }
    }

    ggml_backend_buffer_free(buf);
    ggml_backend_free(backend);
    ggml_free(ctx);

    if (bad) {
        return 1;
    }
    printf("OK: %d copies of %zu MiB verified on the upload stream\\n", ITER, N >> 20);
    return 0;
}
"""

build_new = sub_once(
    BUILD,
    "NVFP4 and MXFP4 layers marked as W4A16 request 8-bit activations, so on Blackwell those layers run through the W4A8 path instead of the native W4A4 path. Set `q4` to keep the native W4A4 path for faster prompt processing at the cost of accuracy, or `q8` to use the W4A8 path for every layer, `auto` uses per-tensor prec metadata (this is the same behavior as when the environment variable is not set).\n"
    "\n"
    "### Unified Memory\n",
    "NVFP4 and MXFP4 layers marked as W4A16 request 8-bit activations, so on Blackwell those layers run through the W4A8 path instead of the native W4A4 path. Set `q4` to keep the native W4A4 path for faster prompt processing at the cost of accuracy, or `q8` to use the W4A8 path for every layer, `auto` uses per-tensor prec metadata (this is the same behavior as when the environment variable is not set).\n"
    "\n"
    "#### GGML_CUDA_UPLOAD_STREAM\n"
    "\n"
    "The environment variable `GGML_CUDA_UPLOAD_STREAM=1` makes the CUDA backend issue host-to-device tensor uploads on a dedicated non-blocking stream instead of the compute stream, so an upload can overlap with the compute already queued on that device. Each copy is tracked by an event of a 64-slot ring and the compute stream waits on that event before reading the tensor, so a read observes the bytes of its own copy. Unset or `0` keeps the current behavior of copying on the compute stream.\n"
    "\n"
    "### Unified Memory\n",
    "секция docs/build.md",
)

llama_files = [
    ("ggml/src/ggml-cuda/ggml-cuda.cu", CUDA, cuda_new),
    ("ggml/src/ggml-backend.cpp", BACKEND, backend_new),
    ("src/llama-context.cpp", CTX, ctx_new),
    ("tests/CMakeLists.txt", TCM, tcm_new),
    ("tests/test-cuda-upload-stream.cpp", TEST, TEST_NEW),
    ("docs/build.md", BUILD, build_new),
]

emit("- правки подготовлены по %d файлам head PR" % len(llama_files))
emit()

# ------------------------------------------------------------------ Strata: база ветки pr-fa-mma
ENG = os.path.join(TMP, "wire-bahooo22_Strata-pr-fa-mma-src_qwen35_q36_engine.cu")
FAH = os.path.join(TMP, "cmp-src_qwen35_q36_fa.cuh")
DOC_EN = os.path.join(TMP, "cmp-docs_research_fa-attention.md")
DOC_RU = os.path.join(TMP, "cmp-docs_research_fa-attention.ru.md")
CML = os.path.join(TMP, "home-CMakeLists.txt")
BENCH = os.path.join(TMP, "cmp-bench_qsa_prompt_attn_sm70_bench.cpp")
eng_txt = load(ENG)
eng_lines = eng_txt.splitlines()
fa_txt = load(FAH)

emit("## 3. Strata: живые якоря ветки pr-fa-mma")
l_inc, _ = first_line(ENG, r'#include "q36_fa\.cuh"', "включение q36_fa.cuh")
l_buf, _ = first_line(ENG, r"__half \*k16 = nullptr", "объявление k16/v16/q16")
l_fa_layer, _ = first_line(ENG, r"int fa_layer = -1;", "объявление fa_layer")
l_fa_decl, _ = first_line(ENG, r"bool fa_check = false;", "объявление fa_check")
l_fa_init, _ = first_line(ENG, r'fa_check = std::getenv\("STRATA_Q36_FA_CHECK"\)', "инициализация fa_check")
l_att, _ = first_line(ENG, r"att = dalloc", "аллокация att")
l_prep, _ = first_line(ENG, r"k_attn_prep<<<", "запуск k_attn_prep")
l_br = line_after(eng_txt, l_prep, r"if \(T > kGemmT\) \{", "attention-развилка prompt-chunk")
emit("  `if (T > kGemmT)` в файле: %d, из них attention-развилка = :%d (первое совпадение шаблона - :1581, "
     "это проекции, не attention)" % (len(re.findall(r"if \(T > kGemmT\)", eng_txt)), l_br))
l_kv, _ = first_line(ENG, r"k_kv_f16<<<", "запуск k_kv_f16")
l_soft, _ = first_line(ENG, r"k_attn_softmax16<<<", "запуск k_attn_softmax16")
l_gate, _ = first_line(ENG, r"k_gate_mul<<<", "запуск k_gate_mul")
l_log, _ = first_line(ENG, r'getenv\("STRATA_Q36_FA_LOG"\)', "getenv в цикле")
FB, _ = first_line(ENG, r"if \(!fa_ok \|\| fa_check\)", "условие откатной ветки cuBLAS")
l_qf16 = line_after(eng_txt, l_kv, r"k_to_f16<<<", "k_to_f16 внутри ветки")
l_fb_end = line_after(eng_txt, FB, r"^\s*if \(fa_ok && fa_check\) \{", "конец срезов cuBLAS") - 1
emit("  cuBLAS-ветка = %d-%d, внутри неё k_to_f16 :%d, softmax :%d" % (FB, l_fb_end, l_qf16, l_soft))
l_cml, _ = first_line(CML, r"add_library\(strata_qwen35 STATIC", "цель strata_qwen35")

# что реально лежит по путям, на которые ссылалась старая шапка: qsa_prompt_attn.cu нет в дереве вовсе
req = urllib.request.Request(
    "https://raw.githubusercontent.com/bahooo22/Strata/pr-fa-mma/bench/qsa_prompt_attn_sm70_bench.cpp",
    headers=UA)
try:
    with urllib.request.urlopen(req, timeout=60) as resp:
        with open(BENCH, "wb") as fh:
            fh.write(resp.read())
    bench_txt = load(BENCH)
    n_mma = bench_txt.count("mma16816")
    emit("- bench/qsa_prompt_attn_sm70_bench.cpp: %d строк, `mma16816` %d совпадений"
         % (len(bench_txt.splitlines()), n_mma))
except Exception as e:
    emit("- bench/qsa_prompt_attn_sm70_bench.cpp: не скачан (%s)" % type(e).__name__)
emit("- src/qwen35/qsa_prompt_attn.cu и prep2/fa-pilot-design.md в дереве отсутствуют (мера pr-anchor-truth),"
     " ссылки шапки на них убраны")
emit()

# новая шапка q36_fa.cuh: только закомментированные строки 1-42 и 83/85 в теле
fa_head_old = "\n".join(fa_txt.splitlines()[:42]) + "\n"
fa_head_new = (
    "// src/qwen35/q36_fa.cuh - the prompt attention of q36 on tensor cores (FA pilot, step 1, second iteration).\n"
    "//\n"
    "// Replaces the cuBLAS branch of the prompt chunk (q36_engine.cu:%d-%d: a strided QK^T GEMM per KV head,\n"
    "// k_attn_softmax16 :%d, then the PV GEMM). The engine keeps that branch as the fallback behind\n"
    "// `if (!fa_ok || fa_check)` :%d, so an unrecognised geometry, KV type or a failed launch still runs cuBLAS.\n"
    "// One flash-style kernel instead: no score buffer, so no tq limit and no ~45 000 launches per 96k prompt.\n"
    "// It runs only for a layer picked by STRATA_Q36_FA_LAYER; the default (fa_layer = -1, declared at :%d) is\n"
    "// the cuBLAS branch, unchanged.\n"
    "//\n"
    "// Why this is not a literal port of llama.cpp's fattn-mma-f16.cuh: that kernel is built on the tl:: fragment\n"
    "// types of ggml-cuda/mma.cuh (1606 lines), which pull in ggml-cuda/common.cuh, and the include directories of\n"
    "// the strata_qwen35 target (CMakeLists.txt:%d) do not see them. The math is the same m16n8k16 f16 -> f32 MMA,\n"
    "// so mma16816 below writes the fragment mapping out from the PTX ISA instead of importing it.\n"
    "//\n"
    "// The tile is now a template: kQs queries per block (4 or 8, so 32 or 64 MMA rows) and kSlice KV positions per\n"
    "// slice (32 or 64). The four combinations are the ones Cfg accepts; the launcher dispatches over them, so the\n"
    "// pilot can pick the tile per layer without touching this file again.\n"
    "//\n"
    "// A block owns one KV head and kG * kQs rows = the G = 8 query heads of that KV head for kQs queries; KV is walked\n"
    "// in slices with an online softmax and the p.v accumulators live in registers across the slices. The warps split\n"
    "// the rows into 16-row MMA tiles (MT of them) and, within a row block, the columns in half: WarpPerM = 2 in every\n"
    "// tile, so a warp owns 16 rows, half of the score columns (ScoreTiles of 8) and half of DV (PvTiles of 8 = 128\n"
    "// columns) - the accumulator is acc[16][4] = 64 registers per thread in all four variants, and the block grows\n"
    "// with the rows (Threads = kThreadsPerRow * kRows: 128 threads for 32 rows, 256 for 64).\n"
    "// The layouts are q36's, passed as strides - they are all multiples of 16 bytes, so nothing is repacked:\n"
    "//   Q [T][H][HD] f16     (q16, declared with k16/v16 at q36_engine.cu:%d, written by k_to_f16 :%d)\n"
    "//   K,V [HKV][P][HD] f16 (k16/v16 :%d, written by k_kv_f16 :%d)\n"
    "//   O [T][H][HD] f32     (att :%d); the gate stays outside this kernel (k_gate_mul :%d).\n"
    "//\n"
    "// K and V share one staged buffer (S.kv): the slice's K is consumed by the score MMA and V by p.v, and the barrier\n"
    "// that already sits between those two phases is what makes the reuse safe. Without the alias the 8x64 tile needs\n"
    "// 128 512 B of shared and sm_80 allows 101 376 B per block, so that variant could not launch at all; with it the\n"
    "// four tiles cost 41 216 / 65 536 / 64 256 / 94 720 B (shared_bytes_of below). The price is that the V load no\n"
    "// longer overlaps the score MMA - it issues one barrier later.\n"
    "//\n"
    "// Second change against the first iteration, and it is a bug fix rather than a knob: the running max of a row used\n"
    "// to live in shared (mrow[kRows]), read by the four threads of the row's quad and written by one of them in the\n"
    "// same slice. No barrier sits between those two, so a quad thread could read the value its leader had just written\n"
    "// for the SAME slice and rescale its row by exp2(0) = 1 instead of the real decay - the lsum of that row would then\n"
    "// grow past the softmax denominator and the row's output would be quietly wrong. The max now lives in the registers\n"
    "// of the quad (m_cur, identical in all four threads because mx is shuffle-reduced), and shared keeps only lsum and\n"
    "// alpha: lsum is touched by the leader alone, alpha is written before and read after a barrier.\n"
    "//\n"
    "// Compiled as part of strata_qwen35 (CMakeLists.txt:%d): q36_engine.cu:%d includes this file. Nothing changes\n"
    "// for a build that does not set STRATA_Q36_FA_LAYER - the kernel is launched only from the branch above.\n"
) % (FB, l_fb_end, l_soft, FB, l_fa_layer, l_cml, l_buf, l_qf16, l_buf, l_kv, l_att, l_gate, l_cml, l_inc)
assert not re.search(CJK_RX, fa_head_new), "в новую шапку попал CJK"
long_head = [len(l) for l in fa_head_new.splitlines() if len(l) > 120]
emit("- новая шапка q36_fa.cuh: %d строк, строк длиннее 120 символов: %d"
     % (len(fa_head_new.splitlines()), len(long_head)))
fa_new = sub_once(fa_txt, fa_head_old, fa_head_new, "шапка q36_fa.cuh")
fa_new = sub_once(
    fa_new,
    "// m16n8k16 (sm_80+): qsa_prompt_attn.cu:57-72 without the Turing fallback - the pilot requires sm_80+, the caller",
    "// m16n8k16 (sm_80+): the PTX ISA layout, without the Turing fallback - the pilot requires sm_80+, the caller",
    "комментарий ядра mma16816",
)
fa_new = sub_once(
    fa_new,
    "// Fragment mapping (PTX ISA, and the comment at qsa_prompt_attn.cu:91-95):",
    "// Fragment mapping (PTX ISA):",
    "комментарий fragment mapping",
)

eng_new = sub_once(
    eng_txt,
    "    // STRATA_Q36_FA_CHECK: rerun the cuBLAS branch on the FA layer and print per-head max abs / cos\n"
    "    bool fa_check = false;\n",
    "    // STRATA_Q36_FA_CHECK: rerun the cuBLAS branch on the FA layer and print per-head max abs / cos\n"
    "    bool fa_check = false;\n"
    "    // STRATA_Q36_FA_LOG: print one launch line per selected layer (read once, not per layer)\n"
    "    bool fa_log = false;\n",
    "объявление fa_log",
)
eng_new = sub_once(
    eng_new,
    "        fa_check = std::getenv(\"STRATA_Q36_FA_CHECK\") != nullptr;\n",
    "        fa_check = std::getenv(\"STRATA_Q36_FA_CHECK\") != nullptr;\n"
    "        fa_log   = std::getenv(\"STRATA_Q36_FA_LOG\") != nullptr;\n",
    "инициализация fa_log",
)
eng_new = sub_once(
    eng_new,
    "                if (fa_ok && std::getenv(\"STRATA_Q36_FA_LOG\"))\n",
    "                if (fa_ok && fa_log)\n",
    "getenv в цикле attention",
)

doc_en_txt = load(DOC_EN)
doc_ru_txt = load(DOC_RU)
# переименование под стиль docs/ апстрима (76 .md из 87 в UPPER_SNAKE) и правка имени ветки:
# ref `fa-mma` отсутствует в bahooo22/Strata (curl rc=22), живая вершина - pr-fa-mma
doc_new = doc_en_txt.replace(
    "Branch `fa-mma`, base `main` 8ee1f346.",
    "Branch `pr-fa-mma`, base `main` 54828c7efb.",
)
if doc_new == doc_en_txt:
    raise AssertionError("в docs/research/fa-attention.md не найдена строка с именем ветки")
emit("- правка документа: `fa-mma` -> `pr-fa-mma`, изменено строк: %d"
     % sum(1 for a, b in zip(doc_en_txt.splitlines(), doc_new.splitlines()) if a != b))
# Номер базы в документе не проверялся ни разу. Мера measure_branch_anchor_2026_11_08.py:
#   compare main...04d13e7aa6 (Niko1221/Strata) -> merge_base 54828c7efb, ahead_by 1, behind_by 94
#   GET /repos/{repo}/commits/8ee1f346 -> HTTP 422 в Niko1221/Strata, bahooo22/Strata,
#     ggml-org/llama.cpp, bahooo22/llama.cpp; контрольный GET /commits/146df3c468 в той же репе -> 200,
#     то есть короткий sha API принимает и 422 здесь означает "такого ref в репозитории нет"
# Поэтому в опубликованном тексте остаётся только sha, подтверждённый меркой.
emit("- якорь базы: 8ee1f346 -> 54828c7efb (merge_base main и pr-fa-mma; прежний sha даёт 422 в 4 репах)")
emit("- пара переводов: в main 0 файлов .ru.md/.en.md, поэтому .ru.md убирается, остаётся один текст")
emit()

strata_files = [
    ("src/qwen35/q36_fa.cuh", fa_txt, fa_new),
    ("src/qwen35/q36_engine.cu", eng_txt, eng_new),
    ("docs/research/fa-attention.md", doc_en_txt, ""),
    ("docs/research/fa-attention.ru.md", doc_ru_txt, ""),
    ("docs/research/FA_ATTENTION.md", "", doc_new),
]

# ------------------------------------------------------------------ сборка патчей и проверка
emit("## 4. Сборка и проверка применимости")
os.makedirs(PATCH_DIR, exist_ok=True)


def build_patch(name, repo_tag, files):
    chunks = []
    for rel, before, after in files:
        a = "a/" + rel if before else "/dev/null"
        b = "b/" + rel if after else "/dev/null"
        d = diff(a, b, before, after)
        if not d:
            raise AssertionError("пустой diff в %s" % rel)
        add, rem = numstat(before, after)
        # git-заголовок обязателен: без `new file mode` добавленный файл применяется как обычный
        # хунк и остаётся untracked, то есть не попадает ни в git diff --numstat, ни в коммит
        if not before:
            head = ["diff --git a/%s b/%s\n" % (rel, rel), "new file mode 100644\n"]
        elif not after:
            head = ["diff --git a/%s b/%s\n" % (rel, rel), "deleted file mode 100644\n"]
        else:
            head = ["diff --git a/%s b/%s\n" % (rel, rel)]
        d = "".join(head) + d
        mode = "added" if not before else ("removed" if not after else "modified")
        chunks.append((rel, d, add, rem))
        emit("- `%s` (%s): в тексте патча +%d/-%d" % (rel, mode, add, rem))
    text = "".join(c[1] for c in chunks)
    path = os.path.join(PATCH_DIR, name)
    save(path, text)
    emit("  -> `%s`: %d строк, %d байт" % (path, len(text.splitlines()), len(text.encode("utf-8"))))
    return path, chunks


def rmtree_writable(path):
    """Удаление scratch-дерева: git делает свои objects 0444, на Windows их надо снять перед unlink."""
    if not os.path.isdir(path):
        return
    for root, dirs, names in os.walk(path):
        for name in dirs + names:
            p = os.path.join(root, name)
            try:
                os.chmod(p, 0o777)
            except OSError:
                pass
    shutil.rmtree(path)


def check_apply(patch, repo_dir, files, chunks):
    """Скрипка базы в чистом дереве, git apply --check, применение, git-numstat и конец файла после применения."""
    rmtree_writable(repo_dir)
    os.makedirs(repo_dir)
    for rel, before, _ in files:
        if not before:
            continue
        p = os.path.join(repo_dir, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        save(p, before)
    env = dict(os.environ, GIT_AUTHOR_NAME="prcheck", GIT_AUTHOR_EMAIL="prcheck@local",
               GIT_COMMITTER_NAME="prcheck", GIT_COMMITTER_EMAIL="prcheck@local")
    def git(*args):
        # autocrlf=false: без него git apply на машине с core.autocrlf=true выкладывает рабочие файлы CRLF,
        # и мера «финальный перевод строки / \r» проверяет конфиг пользователя, а не состояние патча
        cmd = ["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf", "-c", "core.safecrlf=false"]
        return subprocess.run(cmd + list(args), cwd=repo_dir, capture_output=True, text=True, env=env)
    git("init", "-q")
    git("add", "-A")
    base = git("commit", "-q", "-m", "base")
    if base.returncode:
        raise AssertionError("не зафиксирована база в %s: %s" % (repo_dir, base.stderr.strip()[:200]))
    chk = git("apply", "--check", "-v", "-p1", patch)
    # --index: добавленный файл попадает в индекс, и git diff --cached --numstat его видит.
    # Без --index он остаётся untracked, и цифра +46/-0 существует только в моём счётчике.
    app = git("apply", "--index", "-v", "-p1", patch)
    if app.returncode:
        app_plain = git("apply", "-v", "-p1", patch)
        emit("    `--index` не прошёл (rc=%d: %s), повторяю простым apply (rc=%d)"
             % (app.returncode, app.stderr.strip().splitlines()[-1][:160] if app.stderr.strip() else "пусто",
                app_plain.returncode))
        app = app_plain
        stat = git("diff", "--numstat", "HEAD")
    else:
        stat = git("diff", "--cached", "--numstat")
    untracked = [ln for ln in git("status", "--porcelain").stdout.splitlines() if ln.startswith("??")]
    emit("- `%s`: коммит базы rc=%d, git apply --check rc=%d, применение rc=%d"
         % (os.path.basename(patch), base.returncode, chk.returncode, app.returncode))
    for tag, res in (("check", chk), ("apply", app)):
        for ln in res.stderr.splitlines():
            if "Hunk" in ln or "error" in ln or "warning" in ln:
                emit("    %s: %s" % (tag, ln.strip()[:160]))
    git_counts = {}
    for ln in stat.stdout.splitlines():
        emit("    git numstat: %s" % ln)
        parts = ln.split("\t")
        if len(parts) == 3 and parts[0] != "-":
            git_counts[parts[2]] = (int(parts[0]), int(parts[1]))
    emit("    untracked после применения: %d" % len(untracked))
    for ln in untracked:
        emit("      %s" % ln)
    # сверка моего счётчика с git: расхождение = difflib-окно на повторяющейся строке, а не разная правка
    for rel, _d, add, rem in chunks:
        g = git_counts.get(rel)
        if g is None:
            continue
        if g != (add, rem):
            emit("    сверка `%s`: текст патча +%d/-%d, git +%d/-%d -> итог беру из git" % (rel, add, rem, g[0], g[1]))
    # конец файла после применения: CI llama.cpp (editorconfig-checker) требует финальный перевод строки
    for rel, before, after in files:
        p = os.path.join(repo_dir, *rel.split("/"))
        if after:
            with open(p, "rb") as fh:
                raw = fh.read()
            emit("    после применения `%s`: %d байт, финальный \\n = %s, \\r = %s"
                 % (rel, len(raw), raw.endswith(b"\n"), b"\r" in raw))
        else:
            emit("    после применения `%s`: удалён = %s" % (rel, not os.path.exists(p)))
    return chk.returncode, app.returncode, git_counts


emit("### llama #31850")
llama_patch, llama_chunks = build_patch("llama-31850-compliance%s.patch" % SFX, LL_BASE, llama_files)
rc_check_llama, rc_apply_llama, llama_git = check_apply(
    llama_patch, os.path.join(TMP, "prcheck-llama%s" % SFX), llama_files, llama_chunks)
emit()
emit("### Strata #5467")
strata_patch, strata_chunks = build_patch("strata-5467-compliance%s.patch" % SFX, STR_BASE, strata_files)
rc_check_strata, rc_apply_strata, strata_git = check_apply(
    strata_patch, os.path.join(TMP, "prcheck-strata%s" % SFX), strata_files, strata_chunks)

emit()
emit("## 5. Итог по пакету")
emit("- llama: %d файлов, по git diff --cached --numstat +%d/-%d" % (
    len(llama_chunks), sum(v[0] for v in llama_git.values()), sum(v[1] for v in llama_git.values())))
emit("- Strata: %d файлов, по git diff --cached --numstat +%d/-%d"
     % (len(strata_chunks), sum(v[0] for v in strata_git.values()), sum(v[1] for v in strata_git.values())))
emit("- applied через `git apply --index`, поэтому добавленный docs/research/FA_ATTENTION.md стоит в индексе")
emit("  и попадает в numstat; оговорка про untracked из прежнего отчёта снята этой меркой")
emit("- цифры в этом разделе взяты из git diff --numstat после применения, а не из моего счётчика строк в")
emit("  тексте патча: на повторяющихся строках (endif() в tests/CMakeLists.txt) difflib даёт широкое окно, git")
emit("  - минимальное; правка при этом одна и та же, о расхождении пишет строка `сверка` выше")
emit("- пакеты собираются из дампов head-версий, поэтому применяются к head PR, а не к master: rebase - отдельный")
emit("  шаг, его делает главный сеанс, и после него якоря (номера строк в шапке q36_fa.cuh и тексты хунков)")
emit("  переснимаются заново этим же скриптом по новым дампам")
emit("- в пакете нет компиляции, GPU-прогонов, коммитов и любой отправки: только текстовые правки и проверка")
emit("  применимости в scratch-дереве E:\\tmp\\prcheck-*")

rc = 0
if rc_check_llama or rc_apply_llama or rc_check_strata or rc_apply_strata:
    rc = 1
    emit("- ВНИМАНИЕ: git apply вернул ненулевой код, пакет не готов")
for path in (llama_patch, strata_patch):
    txt = load(path)
    cjk = re.findall(CJK_RX, txt)
    tail_ok = txt.endswith("\n")
    emit("- `%s`: %d строк, %d байт, CJK %d, финальный перевод строки %s"
         % (os.path.basename(path), len(txt.splitlines()), len(txt.encode("utf-8")), len(cjk), tail_ok))
    if cjk or not tail_ok:
        rc = 1

with open(REPORT, "w", encoding="utf-8", newline="\n") as fh:
    fh.write("\n".join(log) + "\n")
print("report=%s bytes=%d" % (REPORT, os.path.getsize(REPORT)))
print("apply_check llama=%d/%d strata=%d/%d self_rc=%d" % (
    rc_check_llama, rc_apply_llama, rc_check_strata, rc_apply_strata, rc))
raise SystemExit(rc)
