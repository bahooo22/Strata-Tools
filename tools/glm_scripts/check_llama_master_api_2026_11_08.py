"""Собирается ли тест #31850 на master и где апстрим документирует GGML_-переменные.

    python check_llama_master_api_2026_11_08.py

Два вопроса, от которых зависит судьба PR.

1. tests/test-cuda-upload-stream.cpp (мера llama-pr31850-diffs-2026-11-08.md) вызывает
   ggml_backend_tensor_set_async и ggml_backend_tensor_get_async, а планировочный async-интерфейс
   (iface.get_tensor_async, prefetch_events) - это предмет ОТКРЫТОГО #30966. Если в ggml/include
   master этих функций нет, тест не компилируется на базе PR, и "я собрал локально, тест проходит"
   не означает, что его соберёт CI. Мерим наличие и номера строк в master.
2. Апстрим просит документировать новую переменную окружения и объяснять, почему существующего
   механизма мало. Ищем, где в master лежат GGML_-переменные (имя файла, число упоминаний), чтобы
   правка шла в правильный файл, а не в новый.

Плюс: как в master вообще читают окружение в ggml-backend.cpp (getenv vs std::getenv, есть ли
<cstdlib>) - наш дифф использует необработанный getenv в одном файле и std::getenv в другом.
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
API = "https://api.github.com"
SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
TMP = pathlib.Path(r"E:\tmp")
HDR = "User-Agent: strata-pr-review"


def curl(url: str, dst: pathlib.Path) -> str | None:
    last = None
    for wait in (0, 2, 5, 10, 20):
        if wait:
            time.sleep(wait)
        try:
            subprocess.run(["curl", "-fsSL", "--max-time", "150", "-H", HDR, "-o", str(dst), url], check=True)
            return dst.read_text(encoding="utf-8", errors="replace")
        except subprocess.CalledProcessError as e:
            last = e
    print(f"МЕРКА НЕ СНИТА: {url} -> curl rc {last.returncode if last else '?'}", file=sys.stderr)
    return None


def main() -> int:
    lines = [f"# master: async-API и документация env (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]
    fails = 0

    for p in ("ggml/include/ggml.h", "ggml/src/ggml-backend-impl.h", "ggml/src/ggml-backend.cpp",
              "tests/CMakeLists.txt"):
        t = curl(f"{RAW}/ggml-org/llama.cpp/master/{p}", TMP / f"m-{p.replace('/', '_')}")
        if t is None:
            fails += 1
            continue
        src = t.splitlines()
        lines.append(f"### master {p} - {len(src)} строк")
        for pat in (r"ggml_backend_tensor_set_async", r"ggml_backend_tensor_get_async",
                    r"set_tensor_async", r"get_tensor_async", r"#include <cstdlib>",
                    r"\bgetenv\(", r"std::getenv", r"GGML_SCHED_MAX_COPIES", r"llama_test\(", r"LABEL cuda"):
            hits = [i for i, ln in enumerate(src, 1) if re.search(pat, ln)]
            if hits:
                lines.append(f"- {pat}: {len(hits)} совпадений, строки {hits[:10]}")
        lines.append("")

    # где в master живут GGML_-переменные: дерево docs/
    tr = curl(f"{API}/repos/ggml-org/llama.cpp/git/trees/master?recursive=1", TMP / "m-tree.json")
    if tr is None:
        fails += 1
    else:
        d = json.loads(tr)
        paths = [x["path"] for x in d.get("tree", []) if x.get("type") == "blob"]
        lines.append(f"- master: blob-ов {len(paths)}, обрезано: {d.get('truncated')}")
        cand = [p for p in paths if re.search(r"docs/.*(env|ENV|config)", p)]
        lines.append(f"- файлы docs с env/config в имени: {cand[:20]}")
        for p in ("docs/build-cuda.md", "README.md", "docs/README.md"):
            t = curl(f"{RAW}/ggml-org/llama.cpp/master/{p}", TMP / f"m-doc-{p.replace('/', '_')}")
            if t:
                hits = [ln.strip() for ln in t.splitlines() if "GGML_CUDA_" in ln or "GGML_SCHED" in ln]
                lines.append(f"- {p}: строк {len(t.splitlines())}, строк с GGML_CUDA_/GGML_SCHED: {len(hits)}")
                for h in hits[:8]:
                    lines.append(f"    {h[:150]}")
            else:
                fails += 1
        lines.append("")

    dig = "\n".join(lines) + "\n"
    out = SESS / f"llama-master-api-{dt.date.today():%Y-%m-%d}.md"
    out.write_text(dig, encoding="utf-8")
    print(f"дайджест: {out} строк {dig.count(chr(10))} байт {len(dig.encode('utf-8'))} провалов {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
