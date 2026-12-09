#!/usr/bin/env python3
"""Досъёмка фактов для пакета правок PR: конвенции tests/CMakeLists.txt, target ggml-cuda,
дом для env-переменных в docs, формулировки CONTRIBUTING и тексты docs/research/* из ветки pr-fa-mma.

Только чтение файлов и HTTP GET. Без компиляции и без GPU.
"""

import os
import re
import subprocess
import urllib.request

MASTER = r"E:\tmp\llama-clean"
OUT = r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session\pr-compliance-facts-2026-11-08.md"
TMP = r"E:\tmp"
UA = {"User-Agent": "strata-pr-review"}
REPO = "bahooo22/Strata"
BRANCH = "pr-fa-mma"

lines_out = []


def emit(text=""):
    lines_out.append(text)


def read(path):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


def hits(path, pattern, flags=0):
    if not os.path.isfile(path):
        return None
    rx = re.compile(pattern, flags)
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return [(i, ln.rstrip("\n")) for i, ln in enumerate(fh, 1) if rx.search(ln)]


def dump_rows(rows, limit=12):
    for i, ln in rows[:limit]:
        emit("    %5d | %s" % (i, ln.strip()[:150]))
    if len(rows) > limit:
        emit("    ... ещё %d" % (len(rows) - limit))


def get(url):
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, resp.read()
    except Exception as exc:  # noqa: BLE001 - нужен сам код/текст ошибки
        return getattr(exc, "code", 0), str(exc).encode()


emit("# Факты для пакета правок PR (снимок 2026-11-08, только чтение)")
emit()

emit("## 1. База master: E:\\tmp\\llama-clean")
rc = subprocess.run(["git", "-C", MASTER, "rev-parse", "--short", "HEAD"],
                    capture_output=True, text=True, timeout=30)
emit("- git rev-parse HEAD = `%s` (rc=%d%s)" % (
    rc.stdout.strip() or "нет", rc.returncode,
    ", stderr: " + rc.stderr.strip()[:100] if rc.returncode else ""))
for rel in (r"ggml\src\ggml-cuda\ggml-cuda.cu", r"tests\CMakeLists.txt", r"CONTRIBUTING.md"):
    p = os.path.join(MASTER, rel)
    emit("- %s: %d строк" % (rel, len(read(p).splitlines())) if os.path.isfile(p) else "- %s: файла нет" % rel)

emit()
emit("## 2. tests/CMakeLists.txt: конвенции сборки и меток")
TCM = os.path.join(MASTER, "tests", "CMakeLists.txt")
for label, pat in (("GGML_CUDA", r"GGML_CUDA"), ("LABEL", r"LABEL"),
                   ("ggml-cuda", r"ggml-cuda"), ("LINK", r"LINK"),
                   ("backend (метка)", r"\bbackend\b")):
    rows = hits(TCM, pat) or []
    emit("- `%s`: %d совпадений" % (label, len(rows)))
    dump_rows(rows, 10)

emit()
emit("## 3. Target `ggml-cuda` и его линковка")
rows = hits(os.path.join(MASTER, "ggml", "src", "ggml-cuda", "CMakeLists.txt"),
            r"add_library|target_include|ggml_add_backend|set_target") or []
emit("- ggml/src/ggml-cuda/CMakeLists.txt: %d совпадений" % len(rows))
dump_rows(rows, 10)
rows = hits(os.path.join(MASTER, "ggml", "src", "CMakeLists.txt"),
            r"ggml_add_backend|ggml-cuda|GGML_USE_CUDA") or []
emit("- ggml/src/CMakeLists.txt: %d совпадений" % len(rows))
dump_rows(rows, 10)
rows = hits(os.path.join(MASTER, "ggml", "CMakeLists.txt"), r"BUILD_SHARED_LIBS|add_library") or []
emit("- ggml/CMakeLists.txt: %d совпадений по shared/библиотекам" % len(rows))
dump_rows(rows, 6)

emit()
emit("## 4. GGML_CUDA_* переменные в документации master")
docs = os.path.join(MASTER, "docs")
rx = re.compile(r"GGML_CUDA_[A-Z_]+")
per_file = {}
for root, dirs, files in os.walk(docs):
    dirs[:] = [d for d in dirs if d not in ("archive", ".git")]
    for f in files:
        if not f.endswith(".md"):
            continue
        p = os.path.join(root, f)
        names = set(rx.findall(read(p)))
        if names:
            per_file[os.path.relpath(p, MASTER).replace("\\", "/")] = sorted(names)
if not per_file:
    emit("- ни одного GGML_CUDA_-имени в docs/*.md (кроме archive) - документации env-флагов в апстриме нет")
for rel, names in sorted(per_file.items()):
    emit("- %s: %s" % (rel, ", ".join(names)))

emit()
emit("## 5. Формулировки CONTRIBUTING.md (master)")
CON = os.path.join(MASTER, "CONTRIBUTING.md")
for label, pat in (("regression test", r"regression test"),
                   ("bug fix", r"[Bb]ug[- ]fix"),
                   ("separate PR", r"[Ss]eparate PR|one PR"),
                   ("feature begins with issue", r"[Ff]eature.*issue|issue.*[Ff]eature"),
                   ("duplicate", r"duplicate"),
                   ("AI", r"\bAI\b"),
                   ("squash title", r"commit title|squash")):
    rows = hits(CON, pat) or []
    emit("- `%s`: %d совпадений" % (label, len(rows)))
    dump_rows(rows, 5)

emit()
emit("## 6. Точный текст помощников env в master ggml-cuda.cu (строки 140-180)")
rows = read(os.path.join(MASTER, "ggml", "src", "ggml-cuda", "ggml-cuda.cu")).splitlines()
for i in range(139, 180):
    emit("  %5d | %s" % (i + 1, rows[i].rstrip()[:150]))

emit()
emit("## 7. Файлы docs из ветки Strata %s" % BRANCH)
for rel in ("docs/research/fa-attention.md", "docs/research/fa-attention.ru.md",
            "docs/Q36_FA.md", "src/qwen35/q36_fa.cuh"):
    url = "https://raw.githubusercontent.com/%s/%s/%s" % (REPO, BRANCH, rel)
    st, body = get(url)
    local = os.path.join(TMP, "cmp-" + rel.replace("/", "_"))
    if st == 200:
        with open(local, "wb") as fh:
            fh.write(body)
        txt = body.decode("utf-8", "replace")
        emit("- %s: HTTP %d, %d байт, %d строк, сохранено в %s" % (rel, st, len(body), len(txt.splitlines()), local))
        emit("    первые 3 строки: %s" % " | ".join(l.strip()[:90] for l in txt.splitlines()[:3]))
    else:
        emit("- %s: HTTP %d (%s)" % (rel, st, body.decode("utf-8", "replace")[:80]))

with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
    fh.write("\n".join(lines_out) + "\n")
print("written", OUT, len("\n".join(lines_out).encode("utf-8")), "bytes payload")
