"""Что именно добавили оба PR в двух пересекающихся файлах llama.cpp.

    python overlap_hunks_2026_11_08.py [--pr-a 31850] [--pr-b 30966]

Только GET. Для каждого из общих файлов печатает добавленные строки патча, отбрасывая контекст,
и отдельно — строки, которые выглядят как объявления функций или вызовы. Ответ на вопрос:
наш открытый PR и принятая работа трогают одно и то же место или разные.
Пишет glm/2026-11-08_session/prs-hunks-overlap-2026-11-08.md.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys
import urllib.error
import urllib.request
import time

API = "https://api.github.com"
OWNER, REPO = "ggml-org", "llama.cpp"
SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
HDR = {"User-Agent": "bahooo22-local-probe", "Accept": "application/vnd.github+json"}


def token_from_git() -> str:
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n", capture_output=True, text=True, timeout=30)
    for line in (p.stdout or "").splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip()
    return ""


def get(path: str, tok: str):
    req = urllib.request.Request(API + path, headers={**HDR, "Authorization": f"Bearer {tok}"})
    last = None
    for wait in (0, 2, 5, 10, 20):
        if wait:
            time.sleep(wait)
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
            last = e
    print(f"МЕРКА НЕ СНИТА: GET {path} -> {last}", file=sys.stderr)
    raise SystemExit(1)


def added_lines(files: list, name: str) -> list:
    for f in files:
        if f.get("filename") == name:
            out = []
            for line in (f.get("patch") or "").splitlines():
                if line.startswith("+") and not line.startswith("+++"):
                    t = line[1:].strip()
                    if t:
                        out.append(t)
            return out
    return []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pr-a", type=int, default=31850)
    ap.add_argument("--pr-b", type=int, default=30966)
    ns = ap.parse_args()
    a, b = ns.pr_a, ns.pr_b
    tok = token_from_git()
    if not tok:
        print("МЕРКА НЕ СНИТА: токен не получен", file=sys.stderr)
        return 1
    print(f"токен длины {len(tok)} символов получен (значение не печатается)")
    fa = get(f"/repos/{OWNER}/{REPO}/pulls/{a}/files?per_page=100", tok)
    fb = get(f"/repos/{OWNER}/{REPO}/pulls/{b}/files?per_page=100", tok)
    if not isinstance(fa, list) or not isinstance(fb, list):
        print("МЕРКА НЕ СНИТА: /files вернул не список", file=sys.stderr)
        return 1
    na = {f["filename"] for f in fa}
    nb = {f["filename"] for f in fb}
    common = sorted(na & nb)
    lines = [f"# Добавленные строки в пересекающихся файлах (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]
    for fn in common:
        la, lb = added_lines(fa, fn), added_lines(fb, fn)
        lines.append(f"## {fn}")
        lines.append(f"- #{a}: {len(la)} добавленных строк, #{b}: {len(lb)}")
        lines.append(f"- идентичных добавленных строк: {len({s for s in la} & {s for s in lb})}")
        same = {s for s in la} & {s for s in lb}
        if same:
            lines.append("- общие добавленные строки:")
            for s in sorted(same):
                lines.append(f"  - `{s[:160]}`")
        lines.append(f"- #{a}, добавленные строки (до 40):")
        for s in la[:40]:
            lines.append(f"  - `{s[:160]}`")
        lines.append(f"- #{b}, добавленные строки (до 40):")
        for s in lb[:40]:
            lines.append(f"  - `{s[:160]}`")
        lines.append("")
    txt = "\n".join(lines)
    (SESS / f"prs-hunks-overlap-{dt.date.today():%Y-%m-%d}.md").write_text(txt, encoding="utf-8")
    print(txt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
