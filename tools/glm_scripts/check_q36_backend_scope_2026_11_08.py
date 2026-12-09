"""Собираются ли файлы q36 (src/qwen35) бэкендами HIP, SYCL и Metal, или только CUDA.

    python check_q36_backend_scope_2026_11_08.py

Отвечает на вопрос, который мы пока честно закрываем строкой "Not run: HIP, SYCL, Metal" в
PR Niko1221/Strata#5466/#5467/#5468: если файл не входит ни в одну цель кроме CUDA,
требование CONTRIBUTING "Build every backend a file touches" для него пустое.

Только GET репозитория Niko1221/Strata, ветка main. Ничего не отправляет, ничего не собирает.
Сырые ответы - в E:\\tmp, дайджест - в сеансовый каталог.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"
SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
TMP = pathlib.Path(r"E:\tmp")
HDR = {"User-Agent": "bahooo22-local-probe", "Accept": "application/vnd.github+json"}

WANTED = [
    "CMakeLists.txt",
    "src/CMakeLists.txt",
    "src/qwen35/CMakeLists.txt",
    "setup.py",
    "docs/AMD_HIP.md",
]
KEYS = ("q36_engine", "q36_fa", "qwen35", "HIP", "SYCL", "Metal", "metal", "sycl", "hip", ".cu", ".cpp")


def token_from_git() -> str:
    r = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n", capture_output=True, text=True, timeout=30)
    for line in (r.stdout or "").splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip()
    return ""


def get(url: str, tok: str, raw: bool = False):
    hdr = dict(HDR)
    if tok:
        hdr["Authorization"] = f"Bearer {tok}"
    req = urllib.request.Request(url, headers=hdr)
    last = None
    for wait in (0, 2, 5, 10, 20):
        if wait:
            time.sleep(wait)
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                data = r.read()
                return data.decode("utf-8", "replace") if raw else json.loads(data.decode("utf-8", "replace"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
            last = e
            if isinstance(e, urllib.error.HTTPError) and e.code == 404:
                return {"__404__": url}
    print(f"МЕРКА НЕ СНИТА: {url} -> {last}", file=sys.stderr)
    return None


def main() -> int:
    tok = token_from_git()
    print(f"токен длины {len(tok)} символов получен (значение не печатается)")
    lines = [f"# Область бэкендов файлов q36 (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]
    fails = 0

    # 1. где живут интересующие нас файлы и как называется каталог
    tree = get(f"{API}/repos/Niko1221/Strata/git/trees/main?recursive=1", tok)
    if not isinstance(tree, dict) or "tree" not in tree:
        print("МЕРКА НЕ СНИТА: дерево не получено", file=sys.stderr)
        fails += 1
        paths = []
    else:
        paths = [t["path"] for t in tree["tree"] if t["type"] == "blob"]
        q36 = [p for p in paths if "q36" in p.lower()]
        cmake = [p for p in paths if p.lower().endswith("cmakelists.txt")]
        lines += [f"## Дерево main: файлов {len(paths)}, срезанных на truncated={tree.get('truncated')}", "",
                  f"- файлы с q36 в имени ({len(q36)}): " + (", ".join(q36) if q36 else "нет"),
                  f"- CMakeLists.txt файлов ({len(cmake)}): " + ", ".join(cmake), ""]

    # 2. содержимое файлов сборки, где встречается q36 или имя бэкенда
    for p in (cmake if paths else WANTED):
        if p not in paths and p not in WANTED:
            continue
        txt = get(f"{RAW}/Niko1221/Strata/main/{p}", tok, raw=True)
        if not isinstance(txt, str):
            fails += 1
            continue
        TMP.joinpath(f"strata-main-{p.replace('/', '_')}").write_text(txt, encoding="utf-8")
        hits = []
        for i, line in enumerate(txt.splitlines(), start=1):
            low = line.lower()
            if "q36" in low or "qwen35" in low or re.search(r"\b(hip|sycl|metal|cuda)\b", low) \
               or ".cu" in low or "add_library" in low or "add_executable" in low:
                hits.append(f"{i}: {line.strip()[:170]}")
        lines.append(f"## {p} ({len(txt.splitlines())} строк, релевантных строк {len(hits)})")
        lines += [h for h in hits[:120]] or ["(релевантных строк нет)"]
        lines.append("")

    dig = "\n".join(lines)
    dst = SESS / f"q36-backend-scope-{dt.date.today():%Y-%m-%d}.md"
    dst.write_text(dig, encoding="utf-8")
    print(f"дайджест: {dst} строк {dig.count(chr(10)) + 1} байт {len(dig.encode('utf-8'))} провалов {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
