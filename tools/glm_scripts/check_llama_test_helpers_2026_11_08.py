"""Хелперы tests/CMakeLists в master и где апстрим держит таблицы GGML_-переменных.

    python check_llama_test_helpers_2026_11_08.py

Зачем. Наш #31850 дописывает в tests/CMakeLists.txt две строки: llama_build(...) и llama_test(...).
Мера llama-master-api-2026-11-08.md подтвердила 33 вызова llama_test(, но имени llama_build не
касается: если в master хелпер называется иначе, CI не соберёт тест, и "локально проходит" не
спасает. Ещё надо, чтобы хвост файла совпал с контекстом нашего hunk-а (@@ -422,3 при 424 строках).

Второе: ревьюер просит обосновать переменные окружения и показать, где они документированы. В дереве
master файла с env/ENV в имени нет (только OPENVINO.md и VirtGPU/configuration.md), поэтому смотрим
по содержимому, где живут GGML_CUDA_-строки: docs/build.md, docs/gpu.md, README.md, ggml/README.md,
и печатаем все пути docs/, чтобы не сочинять файл.

Сырьё: кэш дерева master из E:\tmp\m-tree.json (мера llama-master-api), добор только по файлам.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import re
import subprocess
import sys
import time

RAW = "https://raw.githubusercontent.com"
SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
TMP = pathlib.Path(r"E:\tmp")
CANDIDATES = ["docs/build.md", "docs/gpu.md", "ggml/README.md", "docs/README.md", "docs/android.md",
              "docs/doctor.md", "docs/multiproc.md", "docs/pip.md", "docs/timesinks.md", "docs/opengl.md"]


def curl(url: str, dst: pathlib.Path) -> str | None:
    last = None
    for wait in (0, 2, 5):
        if wait:
            time.sleep(wait)
        try:
            subprocess.run(["curl", "-fsSL", "--max-time", "120", "-H", "User-Agent: strata-pr-review",
                            "-o", str(dst), url], check=True)
            return dst.read_text(encoding="utf-8", errors="replace")
        except subprocess.CalledProcessError as e:
            last = e
    print(f"нет: {url} (curl rc {last.returncode if last else '?'})", file=sys.stderr)
    return None


def main() -> int:
    lines = [f"# Хелперы тестов и дом GGML_-переменных (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]

    p = TMP / "m-tests_CMakeLists.txt"
    src = p.read_text(encoding="utf-8", errors="replace").splitlines()
    lines.append(f"### master tests/CMakeLists.txt - {len(src)} строк")
    for pat in (r"function\(llama_build", r"function\(llama_test", r"\bllama_build\(", r"LABEL cuda",
                r"GGML_CUDA"):
        hits = [i for i, ln in enumerate(src, 1) if re.search(pat, ln)]
        lines.append(f"- /{pat}/: {len(hits)}" + (f", строки {hits[:12]}" if hits else ""))
    lines.append("")
    lines.append("#### хвост (последние 16 строк) - контекст нашего hunk -422,3")
    for i in range(max(1, len(src) - 15), len(src) + 1):
        lines.append(f"  {i:5d} | {src[i-1].rstrip()[:150]}")
    lines.append("")
    lines.append("#### определения функций llama_*")
    for i, ln in enumerate(src, 1):
        if re.search(r"^\s*function\(", ln, re.I):
            lines.append(f"  {i:5d} | {ln.strip()[:150]}")
    lines.append("")

    tree = json.loads((TMP / "m-tree.json").read_text(encoding="utf-8", errors="replace"))
    paths = [x["path"] for x in tree.get("tree", []) if x.get("type") == "blob"]
    docs = sorted(x for x in paths if x.startswith("docs/"))
    lines.append(f"- docs/ в master: {len(docs)} файлов")
    lines.append("    " + ", ".join(docs[:40]))
    lines.append("")

    for c in CANDIDATES:
        t = curl(f"{RAW}/ggml-org/llama.cpp/master/{c}", TMP / f"th-{c.replace('/', '_')}")
        if not t:
            continue
        hits = [ln.strip() for ln in t.splitlines() if re.search(r"GGML_[A-Z_]+", ln)]
        lines.append(f"- {c}: {len(t.splitlines())} строк, строк с GGML_*: {len(hits)}")
        for h in hits[:10]:
            lines.append(f"    {h[:150]}")
    lines.append("")

    dig = "\n".join(lines) + "\n"
    out = SESS / f"llama-test-helpers-{dt.date.today():%Y-%m-%d}.md"
    out.write_text(dig, encoding="utf-8")
    print(f"дайджест: {out} строк {dig.count(chr(10))} байт {len(dig.encode('utf-8'))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
