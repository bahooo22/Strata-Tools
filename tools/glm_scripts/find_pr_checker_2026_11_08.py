"""Где живёт код бота, который пишет "PR Template not respected" и "AI-generated content".

    python find_pr_checker_2026_11_08.py

Предыдущие две попытки мимо: каталог .github/scripts - 404, поиск по файлам .github ничего не дал,
перечисление каталога github/ в корне - тоже 404. Здесь берём рекурсивное дерево всего репозитория master,
оставляем только файлы-скрипты (py/sh/js/ts/mjs) и файлы, чей путь содержит "github", "bot", "pr",
скачиваем кандидатов и ищем маркеры. Дополнительно скачиваем ci/README.md и рабочие файлы
editorconfig/code-style, чтобы понять, чем меряется шаблон и что запускается на PR из форка.

Только GET ggml-org/llama.cpp. Ничего не отправляет. Дайджест - в сеансовый каталог, сырьё - в E:\\tmp.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"
SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
TMP = pathlib.Path(r"E:\tmp")
HDR = {"User-Agent": "bahooo22-local-probe", "Accept": "application/vnd.github+json"}

NEEDLES = ("PR_TEMPLATE", "AI_DETECTED", "Template not respected", "AI-generated",
           "pull_request_template", "contribution guidelines")
EXTS = (".py", ".sh", ".js", ".ts", ".mjs", ".cjs", ".yml", ".yaml")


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
    print(f"МЕРКА НЕ СНИТА: {url} -> {last}", file=sys.stderr)
    return None


def main() -> int:
    tok = token_from_git()
    print(f"токен длины {len(tok)} символов получен (значение не печатается)")
    out = [f"# Где код проверки PR-шаблона в llama.cpp (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]
    fails = 0

    tree = get(f"{API}/repos/ggml-org/llama.cpp/git/trees/master?recursive=1", tok)
    if not isinstance(tree, dict) or "tree" not in tree:
        print("МЕРКА НЕ СНИТА: дерево master не получено", file=sys.stderr)
        return 1
    blobs = [t for t in tree["tree"] if t["type"] == "blob"]
    out.append(f"- файлов в master: {len(blobs)}, дерево обрезано: {tree.get('truncated')}")
    gh = [t["path"] for t in blobs if t["path"].startswith(".github/")]
    out.append(f"- файлов в .github: {len(gh)}")
    out.append("- .github: " + ", ".join(gh))
    out.append("")

    cands = [p for p in gh if p.endswith(EXTS)]
    cands += [p for p in (t["path"] for t in blobs if t["type"] == "blob")
              if p.endswith((".py", ".sh")) and ("github" in p.lower() or "bot" in p.lower() or "pr" in p.lower())]
    cands = sorted(set(cands))
    out.append(f"## Файлы-кандидаты на проверку маркеров: {len(cands)}")
    out.append("")

    hits = []
    for p in cands:
        txt = get(f"{RAW}/ggml-org/llama.cpp/master/{urllib.parse.quote(p)}", tok, raw=True)
        if not isinstance(txt, str):
            fails += 1
            continue
        found = [n for n in NEEDLES if n in txt]
        if not found:
            continue
        TMP.joinpath("llama-" + p.replace("/", "_").replace(".github", "github")).write_text(txt, encoding="utf-8")
        lines = txt.splitlines()
        block = [f"### {p}  ({len(lines)} строк, маркеры: {', '.join(found)})"]
        for i, line in enumerate(lines):
            if any(n in line for n in found):
                lo, hi = max(0, i - 8), min(len(lines), i + 10)
                block.append(f"строки {lo + 1}-{hi}:")
                block.append("```")
                block.extend(lines[lo:hi])
                block.append("```")
        hits.append("\n".join(block))

    if hits:
        out += ["## Совпадения", ""] + hits
    else:
        out.append("## Совпадений нет ни в одном файле-кандидате - мерка неполная, маркеры задаёт не скрипт репозитория")
        fails += 1
    out.append("")

    for extra in ("ci/README.md", ".github/workflows/editorconfig.yml", ".github/workflows/code-style.yml"):
        txt = get(f"{RAW}/ggml-org/llama.cpp/master/{extra}", tok, raw=True)
        if not isinstance(txt, str):
            fails += 1
            continue
        TMP.joinpath("llama-" + extra.replace("/", "_")).write_text(txt, encoding="utf-8")
        out.append(f"## {extra} ({len(txt.splitlines())} строк)")
        out.append("```")
        out.append("\n".join(txt.splitlines()[:120]))
        out.append("```")
        out.append("")

    dig = "\n".join(out)
    dst = SESS / f"pr-checker-code-{dt.date.today():%Y-%m-%d}.md"
    dst.write_text(dig, encoding="utf-8")
    print(f"дайджест: {dst} строк {dig.count(chr(10)) + 1} байт {len(dig.encode('utf-8'))} провалов {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
