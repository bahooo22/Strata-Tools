"""LABEL в тестах master, дом runtime-переменных и docs/moe-cache.md.

    python check_llama_env_home_2026_11_08.py

Три остатка, без которых правки #31850 нельзя выпускать.

1. Мера llama-test-helpers-2026-11-08.md: в master "LABEL cuda" - 0 совпадений. Значит либо метка
   называется иначе, либо CUDA-тесты помечают другим способом, и наша строка
   `llama_test(... LABEL cuda)` может выводиться из нужного job-а (или наоборот тянуть CUDA-тест
   в CPU-прогон). Печатаем ВСЕ строки с LABEL и определения llama_build/llama_test - по факту.
2. Где апстрим документирует runtime-переменные GGML_-*: в docs/ файла с env в имени нет. Ищем по
   всему дереву master пути с env в имени и читаем docs/moe-cache.md - он про ту же подсистему
   (sched_copy_experts, кэш экспертов), и именно туда просятся и GGML_MOE_TRACE, и GGML_SCHED_COPIES.
3. Как в ggml-cuda.cu принято читать окружение (std::getenv vs getenv, есть ли обёртка) - чтобы
   обоснование "почему существующего механизма мало" опиралось на фактическую конвенцию файла.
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
    lines = [f"# LABEL, env-дом и moe-cache (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]
    fails = 0

    t = TMP / "m-tests_CMakeLists.txt"
    if t.exists():
        src = t.read_text(encoding="utf-8", errors="replace").splitlines()
        lab = [(i, ln.strip()[:120]) for i, ln in enumerate(src, 1) if "LABEL" in ln]
        labels = sorted({m for _, ln in lab for m in re.findall(r'LABEL\s+"?([^"\n]+?)"?\s*(?:\)|$)', ln)})
        lines.append(f"- строки с LABEL: {len(lab)}")
        for i, ln in lab[:14]:
            lines.append(f"    {i:4d} | {ln}")
        lines.append(f"- словарь меток: {labels}")
        lines.append("")
        lines.append("#### function(llama_build) и function(llama_test) целиком")
        for start in (7, 33, 98):
            for i in range(start, min(start + 26, len(src))):
                lines.append(f"  {i:5d} | {src[i-1].rstrip()[:140]}")
                if src[i - 1].strip().startswith("endfunction"):
                    break
            lines.append("  ---")
        lines.append("")
    else:
        fails += 1

    tree = json.loads((TMP / "m-tree.json").read_text(encoding="utf-8", errors="replace"))
    paths = [x["path"] for x in tree.get("tree", []) if x.get("type") == "blob"]
    envp = [p for p in paths if re.search(r"env", p, re.I)]
    lines.append(f"- путей с env в имени: {len(envp)} -> {envp[:20]}")
    lines.append("")

    for doc in ("docs/moe-cache.md",):
        d = curl(f"{RAW}/ggml-org/llama.cpp/master/{doc}", TMP / f"eh-{doc.replace('/', '_')}")
        if d is None:
            fails += 1
            continue
        src = d.splitlines()
        lines.append(f"### master {doc} - {len(src)} строк, {len(d.encode('utf-8'))} байт")
        for pat in (r"GGML_[A-Z_]+", r"^#", r"\|\s*`"):
            hits = [i for i, ln in enumerate(src, 1) if re.search(pat, ln)]
            lines.append(f"- /{pat}/: {len(hits)}" + (f", строки {hits[:14]}" if hits else ""))
        lines.append("")
        lines.append("#### заголовки и все упоминания GGML_-переменных")
        for i, ln in enumerate(src, 1):
            if ln.startswith("#") or re.search(r"GGML_[A-Z_]+", ln):
                lines.append(f"  {i:4d} | {ln.strip()[:150]}")
        lines.append("")

    g = curl(f"{RAW}/ggml-org/llama.cpp/master/ggml/src/ggml-cuda/ggml-cuda.cu", TMP / "eh-ggml-cuda.cu")
    if g:
        src = g.splitlines()
        hits = [(i, ln.strip()[:140]) for i, ln in enumerate(src, 1) if re.search(r"getenv", ln)]
        lines.append(f"- master ggml-cuda.cu ({len(src)} строк): getenv на строках {[i for i, _ in hits]}")
        for i, ln in hits:
            lines.append(f"    {i:5d} | {ln}")
        lines.append("")
    else:
        fails += 1

    dig = "\n".join(lines) + "\n"
    out = SESS / f"llama-env-home-{dt.date.today():%Y-%m-%d}.md"
    out.write_text(dig, encoding="utf-8")
    print(f"дайджест: {out} строк {dig.count(chr(10))} байт {len(dig.encode('utf-8'))} провалов {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
