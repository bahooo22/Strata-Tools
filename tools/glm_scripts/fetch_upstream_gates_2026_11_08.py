"""Где именно апстрим проверяет шаблон PR и «AI-generated content», плюс AGENTS.md и гайд замеров.

    python fetch_upstream_gates_2026_11_08.py

Только GET. Делает:
  - листинг .github и .github/workflows ggml-org/llama.cpp, скачивает каждый .py и .sh оттуда,
    ищет подстроки PR_TEMPLATE, AI_DETECTED, "Template not respected", "AI-generated";
  - AGENTS.md llama.cpp (master) целиком;
  - AGENTS.md, docs/COMMUNITY_BENCHMARKS.md и каталог issue/PR-шаблонов Niko1221/Strata (main);
  - состояние issues Strata #5464 и #5465 (state, комментарии мейнтейнеров).
Сырьё — в E:\\tmp, дайджест — в сеансовый каталог. Ничего не отправляет и не меняет на GitHub.
"""
from __future__ import annotations

import base64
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
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")
NEEDLES = ("PR_TEMPLATE", "AI_DETECTED", "Template not respected", "AI-generated", "pull_request_template")


def scrub(txt: str) -> str:
    if not txt:
        return ""
    n = len(CJK.findall(txt))
    t = CJK.sub("?", txt).replace("\r\n", "\n").replace("\r", "\n")
    return t + (f"\n[CJK {n}]\n" if n else "")


def token_from_git() -> str:
    r = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n", capture_output=True, text=True, timeout=30)
    for line in (r.stdout or "").splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip()
    return ""


def fetch(url: str, tok: str, raw_body: bool = False, accept: str = ""):
    hdr = dict(HDR)
    if accept:
        hdr["Accept"] = accept
    if tok:
        hdr["Authorization"] = f"Bearer {tok}"
    req = urllib.request.Request(url, headers=hdr)
    last = None
    for wait in (0, 2, 5, 10, 20):
        if wait:
            time.sleep(wait)
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                data = r.read()
                return data.decode("utf-8", "replace") if raw_body else json.loads(data.decode("utf-8", "replace"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
            last = e
    print(f"МЕРКА НЕ СНИТА: {url} -> {last}", file=sys.stderr)
    return None


def listing(repo: str, branch: str, path: str, tok: str) -> list:
    r = fetch(f"{API}/repos/{repo}/contents/{path}?ref={branch}", tok)
    return r if isinstance(r, list) else []


def main() -> int:
    tok = token_from_git()
    print(f"токен длины {len(tok)} символов получен (значение не печатается)")
    out = [f"# Gates апстрима и правила Strata (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]
    fails = 0

    def sec(title: str, body: str):
        out.append(f"## {title}")
        out.append("")
        out.append(body.rstrip() or "ПУСТО — мерка не снята")
        out.append("")

    # 1. где лежит проверка шаблона
    hits = []
    for path in (".github", ".github/scripts", ".github/workflows"):
        for ent in listing("ggml-org/llama.cpp", "master", path, tok):
            name = ent["name"]
            if not (name.endswith(".py") or name.endswith(".sh") or name.endswith(".yml") or name.endswith(".yaml")):
                continue
            url = f"{RAW}/ggml-org/llama.cpp/master/{ent['path']}"
            txt = fetch(url, tok, raw_body=True)
            if txt is None:
                fails += 1
                continue
            found = [n for n in NEEDLES if n in txt]
            if not found:
                continue
            TMP.joinpath(f"llama-{name}").write_text(txt, encoding="utf-8")
            lines = txt.splitlines()
            marks = [i for i, l in enumerate(lines) if any(n in l for n in NEEDLES)]
            block = []
            for i in marks:
                lo, hi = max(0, i - 12), min(len(lines), i + 16)
                block.append(f"# {ent['path']} строки {lo + 1}-{hi}, найдено: {', '.join(found)}")
                block.append("```")
                block.extend(scrub("\n".join(lines[lo:hi])).splitlines())
                block.append("```")
            hits.append("\n".join(block))
    if hits:
        sec("llama.cpp: код проверки шаблона и AI-детекта (фрагменты вокруг совпадений)", "\n\n".join(hits))
    else:
        sec("llama.cpp: код проверки шаблона", "Совпадений нет ни в одном файле .github — мерка неполная, искать в workflows дальше")
        fails += 1

    # 2. AGENTS.md llama.cpp
    txt = fetch(f"{RAW}/ggml-org/llama.cpp/master/AGENTS.md", tok, raw_body=True)
    if txt:
        TMP.joinpath("llama-AGENTS.md").write_text(txt, encoding="utf-8")
        sec("llama.cpp master: AGENTS.md", scrub(txt))
    else:
        fails += 1

    # 3. правила Strata
    for path in ("AGENTS.md", "docs/COMMUNITY_BENCHMARKS.md"):
        txt = fetch(f"{RAW}/Niko1221/Strata/main/{path}", tok, raw_body=True)
        if txt:
            TMP.joinpath(f"strata-{path.replace('/', '_')}").write_text(txt, encoding="utf-8")
            sec(f"Strata main: {path}", scrub(txt))
        else:
            fails += 1
    for ent in listing("Niko1221/Strata", "main", ".github/ISSUE_TEMPLATE", tok):
        if not ent["name"].endswith(".md"):
            continue
        txt = fetch(ent["download_url"], tok, raw_body=True)
        if txt:
            sec(f"Strata: .github/ISSUE_TEMPLATE/{ent['name']}", scrub(txt))

    # 4. состояние issues Strata
    for n in (5464, 5465):
        it = fetch(f"{API}/repos/Niko1221/Strata/issues/{n}", tok)
        com = fetch(f"{API}/repos/Niko1221/Strata/issues/{n}/comments?per_page=100", tok) or []
        if not it:
            fails += 1
            continue
        body = [f"- состояние: {it.get('state')}, комментариев {len(com)}, обновлён {it.get('updated_at')}"]
        body.append(f"- тело:\n```\n{scrub((it.get('body') or '')[:4000]).rstrip()}\n```")
        for c in com:
            body.append(f"- [{(c.get('created_at') or '')[:16]}] {c['user']['login']}:\n```\n"
                        f"{scrub(c.get('body') or '').rstrip()}\n```")
        sec(f"Strata#{n}", "\n".join(body))

    dig = "\n".join(out)
    dst = SESS / f"upstream-gates-{dt.date.today():%Y-%m-%d}.md"
    dst.write_text(dig, encoding="utf-8")
    print(f"дайджест: {dst} строк {dig.count(chr(10)) + 1} байт {len(dig.encode('utf-8'))} провалов GET {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
