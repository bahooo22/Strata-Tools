"""Содержимое workflow-файлов llama.cpp, которые могут давать комментарии бота на PR.

    python fetch_llama_workflows_2026_11_08.py

Маркеров "PR Template not respected" / "AI-generated content" ни в одном файле репозитория нет
(pr-checker-code-2026-11-08.md), поэтому остаётся проверить, что делают сами workflow и кто такой
ggml-gh-bot. Скачиваем целиком файлы, найденные по именам в дереве master:
  ai-issues.yml, behavior-check.yml, pr-draft-label.yml, pr-video-demo-label.yml, models-check.yml,
  check-vendor.yml, close-issue.yml, labeler.yml, .github/pull_request_template.md,
  а также ci/run.sh - чем именно меряется "полный CI локально".

Только GET. Дайджест - в сеансовый каталог, сырьё - в E:\\tmp.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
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

WANT = [
    ".github/workflows/ai-issues.yml",
    ".github/workflows/behavior-check.yml",
    ".github/workflows/pr-draft-label.yml",
    ".github/workflows/pr-video-demo-label.yml",
    ".github/workflows/models-check.yml",
    ".github/workflows/check-vendor.yml",
    ".github/workflows/close-issue.yml",
    ".github/workflows/labeler.yml",
    ".github/pull_request_template.md",
    "ci/run.sh",
]
KEYS = ("bot", "template", "AI", "draft", "label", "comment")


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
    out = [f"# Workflow-файлы llama.cpp, отвечающие за проверку PR (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]
    fails = 0
    for p in WANT:
        txt = get(f"{RAW}/ggml-org/llama.cpp/master/{urllib.parse.quote(p)}", tok, raw=True)
        if not isinstance(txt, str):
            fails += 1
            out.append(f"## {p}\n\nНЕ ПОЛУЧЕНО - мерка не снята\n")
            continue
        TMP.joinpath("llama-" + p.replace("/", "_").replace(".github", "github")).write_text(txt, encoding="utf-8")
        lines = txt.splitlines()
        hits = [f"{i}: {ln.strip()[:175]}" for i, ln in enumerate(lines, 1)
                if any(k in ln for k in KEYS)]
        out.append(f"## {p}  ({len(lines)} строк, строк с маркерами {len(hits)})")
        out.append("```")
        out.append("\n".join(lines[:200]))
        out.append("```")
        out.append("")
        out.append("### строки с маркерами (bot / template / AI / draft / label / comment)")
        out.append("```")
        out.extend(hits[:80] or ["нет"])
        out.append("```")
        out.append("")

    dig = "\n".join(out)
    dst = SESS / f"llama-workflows-{dt.date.today():%Y-%m-%d}.md"
    dst.write_text(dig, encoding="utf-8")
    print(f"дайджест: {dst} строк {dig.count(chr(10)) + 1} байт {len(dig.encode('utf-8'))} провалов {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
