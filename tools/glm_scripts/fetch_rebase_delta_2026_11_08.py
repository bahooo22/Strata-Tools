"""Насколько наши ветки отстают от апстрима и что именно сдвинулось в наших файлах.

    python fetch_rebase_delta_2026_11_08.py

Только GET. Собирает:
  - сравнение базы и текущего HEAD для ggml-org/llama.cpp (база cf659f240b) и Niko1221/Strata (база 146df3c468):
    число коммитов дельты, её файлы, и отдельно - файлы, которые трогают наши PR, с фрагментами патча;
  - список файлов каждого из четырёх наших PR, чтобы пересечение считалось по факту, а не по памяти;
  - skills/code-review/SKILL.md из llama.cpp master;
  - листинг каталога github/ в llama.cpp и скачивание файлов, где встречается проверка шаблона или AI-детект.
Дайджест - в сеансовый каталог, сырые ответы - в E:\\tmp. Никуда ничего не отправляет.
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
CJK = re.compile("[\\u3040-\\u30ff\\u3400-\\u4dbf\\u4e00-\\u9fff\\uf900-\\ufaff\\uff00-\\uffef]")

OURS = {
    "ggml-org/llama.cpp": {
        31850: "cf659f240b",
    },
    "Niko1221/Strata": {
        5466: "146df3c468",
        5467: "146df3c468",
        5468: "146df3c468",
    },
}
NEEDLES = ("PR_TEMPLATE", "AI_DETECTED", "Template not respected", "AI-generated")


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


def fetch(url: str, tok: str, raw_body: bool = False):
    hdr = dict(HDR)
    if tok:
        hdr["Authorization"] = f"Bearer {tok}"
    req = urllib.request.Request(url, headers=hdr)
    last = None
    for wait in (0, 2, 5, 10, 20, 30):
        if wait:
            time.sleep(wait)
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                data = r.read()
                return data.decode("utf-8", "replace") if raw_body else json.loads(data.decode("utf-8", "replace"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
            last = e
    print(f"МЕРКА НЕ СНИТА: {url} -> {last}", file=sys.stderr)
    return None


def main() -> int:
    tok = token_from_git()
    print(f"токен длины {len(tok)} символов получен (значение не печатается)")
    out = [f"# Дельта апстрима под нашими ветками (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]
    fails = 0

    def sec(title: str, body: str):
        nonlocal out
        out += [f"## {title}", "", body.rstrip() or "ПУСТО - мерка не снята", ""]

    our_files: dict[str, set] = {}
    for repo, prs in OURS.items():
        our_files[repo] = set()
        for n, base in prs.items():
            files = fetch(f"{API}/repos/{repo}/pulls/{n}/files?per_page=100", tok)
            if not isinstance(files, list):
                fails += 1
                continue
            for f in files:
                our_files[repo].add(f["filename"])
            out.append(f"- {repo}#{n}: файлов {len(files)}, база {base} - "
                       + ", ".join(sorted(f['filename'] for f in files)))
    out.append("")

    for repo, prs in OURS.items():
        head = "master" if repo.endswith("llama.cpp") else "main"
        base = sorted(set(prs.values()))[0]
        cmp_ = fetch(f"{API}/repos/{repo}/compare/{base}...{head}", tok)
        if not cmp_:
            fails += 1
            continue
        commits = cmp_.get("commits") or []
        files = cmp_.get("files") or []
        inter = [f for f in files if f["filename"] in our_files[repo]]
        body = [
            f"- дельта {base}...{head}: коммитов {cmp_.get('total_commits')} (список {len(commits)}), "
            f"файлов в сравнении {len(files)} (лимит API 300), пересечение с нашими файлами {len(inter)}",
            f"- HEAD {head}: {(commits[-1]['sha'] if commits else '?')[:10]} "
            f"{(commits[-1]['commit']['message'].splitlines()[0] if commits else '')[:90]}",
            "",
            "### коммиты дельты, задевающие наши файлы",
        ]
        for c in commits:
            cm = fetch(f"{API}/repos/{repo}/commits/{c['sha']}", tok)
            if not cm:
                continue
            touched = [f["filename"] for f in (cm.get("files") or []) if f["filename"] in our_files[repo]]
            if touched:
                body.append(f"- {c['sha'][:10]} {(c['commit']['message'].splitlines()[0])[:80]} -> {', '.join(touched)}")
        body += ["", "### что именно изменилось в наших файлах"]
        for f in inter:
            body.append(f"#### {f['filename']}  (+{f.get('additions')} / -{f.get('deletions')})")
            body.append("```diff")
            body.append(scrub(f.get("patch") or "").rstrip()[:6000])
            body.append("```")
        sec(f"{repo}", "\n".join(body))

    txt = fetch(f"{RAW}/ggml-org/llama.cpp/master/skills/code-review/SKILL.md", tok, raw_body=True)
    if txt:
        TMP.joinpath("llama-code-review-SKILL.md").write_text(txt, encoding="utf-8")
        sec("llama.cpp master: skills/code-review/SKILL.md", scrub(txt))
    else:
        fails += 1

    hits = []
    ents = fetch(f"{API}/repos/ggml-org/llama.cpp/contents/github?ref=master", tok)
    for ent in (ents if isinstance(ents, list) else []):
        if not ent["name"].endswith(".py"):
            continue
        t = fetch(ent["download_url"], tok, raw_body=True)
        if t and any(n in t for n in NEEDLES):
            TMP.joinpath(f"llama-github-{ent['name']}").write_text(t, encoding="utf-8")
            lines = t.splitlines()
            for i, line in enumerate(lines):
                if any(n in line for n in NEEDLES):
                    lo, hi = max(0, i - 14), min(len(lines), i + 18)
                    hits.append(f"# {ent['path']} строки {lo + 1}-{hi}\n```")
                    hits.append(scrub("\n".join(lines[lo:hi])))
                    hits.append("```")
    if hits:
        sec("llama.cpp github/: код проверки шаблона и AI-детекта", "\n".join(hits))
    else:
        out.append("## Проверка шаблона: файл не найден в каталоге github/ - мерка неполная\n")
        fails += 1

    dig = "\n".join(out)
    dst = SESS / f"rebase-delta-{dt.date.today():%Y-%m-%d}.md"
    dst.write_text(dig, encoding="utf-8")
    print(f"дайджест: {dst} строк {dig.count(chr(10)) + 1} байт {len(dig.encode('utf-8'))} провалов GET {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
