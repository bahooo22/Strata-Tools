"""Как master читает env в ggml-cuda.cu и какие ctest-метки реально отбирает CI.

    python check_ci_labels_2026_11_08.py

Зачем. Два конкретных пункта соответствия для #31850:

1. master ggml-cuda.cu читает getenv не напрямую, а через помощники на строках 144/149/154
   (мера llama-env-home-2026-11-08.md). Наш дифф вставляет `static const bool upload_stream =
   std::getenv(...) != nullptr;` мимо них. Печатаем 130-175 - надо назвать помощники и показать,
   как именно их звать.
2. Метка `LABEL cuda` в master tests/CMakeLists.txt не встречается (0 совпадений), словарь меток:
   main, behavior, model, backend, python. Значит либо CI отбирает тесты по другому списку и наша
   метка мёртвая, либо cuda там всё-таки есть и живёт в ci/run.sh / workflow. Тянем ci/run.sh,
   docs/development/debugging-tests.md и .github/workflows/tests.yml (если есть) и ищем label-фильтры.
"""
from __future__ import annotations

import datetime as dt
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
    lines = [f"# Помощники env в ggml-cuda.cu и метки CI (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]

    g = (TMP / "eh-ggml-cuda.cu").read_text(encoding="utf-8", errors="replace").splitlines()
    lines.append("#### master ggml-cuda.cu, строки 130-175 (помощники чтения env)")
    for i in range(130, 176):
        if g[i - 1].strip():
            lines.append(f"  {i:5d} | {g[i-1].rstrip()[:150]}")
    lines.append("")
    names = {m.group(1) for ln in g for m in [re.search(r"static\s+(?:bool|int|const char \*)\s+(\w+)\s*\(", ln)] if m}
    lines.append(f"- имена помощников env, найденных в файле: {sorted(names)}")
    # кто вызывает помощников
    for pat in (r"getenv_bool", r"getenv_int", r"getenv_str", r"ggml_cuda_get_env", r"parse_int"):
        hits = [i for i, ln in enumerate(g, 1) if re.search(pat, ln)]
        if hits:
            lines.append(f"- /{pat}/: {len(hits)} строки {hits[:14]}")
    lines.append("")

    for p in ("ci/run.sh", "docs/development/debugging-tests.md", ".github/workflows/tests.yml",
              ".github/workflows/ci-docs.yml", ".github/workflows/build.yml"):
        t = curl(f"{RAW}/ggml-org/llama.cpp/master/{p}", TMP / f"ci-{p.replace('/', '_')}")
        if t is None:
            continue
        src = t.splitlines()
        lab = [(i, ln.strip()[:150]) for i, ln in enumerate(src, 1)
               if re.search(r"ctest|-L\s|\-LE|--label-regex|--tests-regex|LABEL", ln)]
        lines.append(f"### master {p} - {len(src)} строк, строк с ctest/label: {len(lab)}")
        for i, ln in lab[:14]:
            lines.append(f"  {i:5d} | {ln}")
        lines.append("")

    dig = "\n".join(lines) + "\n"
    out = SESS / f"llama-env-labels-{dt.date.today():%Y-%m-%d}.md"
    out.write_text(dig, encoding="utf-8")
    print(f"дайджест: {out} строк {dig.count(chr(10))} байт {len(dig.encode('utf-8'))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
