"""Первичники для доведения наших PR до требований апстрима.

    python fetch_pr_compliance_2026_11_08.py

Только GET. Собирает в один дайджест:
  - .github/pull_request_template.md и CONTRIBUTING.md из master ggml-org/llama.cpp;
  - тело PR #31850, все его коммиты (message целиком) и комментарии обсуждения целиком,
    включая хвост бота, который в раннем снимке обрезался;
  - CONTRIBUTING.md и PR-шаблоны Niko1221/Strata и тела трёх наших PR там.
Сырьё дублируется в E:\\tmp, дайджест — в сеансовый каталог. Ничего не отправляет.
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"
SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
TMP = pathlib.Path(r"E:\tmp")
HDR = {"User-Agent": "bahooo22-local-probe", "Accept": "application/vnd.github+json"}
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\u3000-\u303f\uff00-\uffef]")


def scrub(txt: str) -> str:
    if not txt:
        return ""
    n = len(CJK.findall(txt))
    t = CJK.sub("?", txt)
    t = t.replace("\r\n", "\n").replace("\r", "\n")
    return (t + f"\n[CJK {n}]\n" if n else t)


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
    for wait in (0, 2, 5, 10, 20):
        if wait:
            import time
            time.sleep(wait)
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                data = r.read()
                return data.decode("utf-8", "replace") if raw_body else json.loads(data.decode("utf-8", "replace"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
            last = e
    print(f"МЕРКА НЕ СНИТА: {url} -> {last}", file=sys.stderr)
    return None


def main() -> int:
    tok = token_from_git()
    print(f"токен длины {len(tok)} символов получен (значение не печатается)")
    out = [f"# Первичники требований к PR (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]
    marks = 0

    def sec(title: str, body: str):
        nonlocal marks
        out.append(f"## {title}")
        out.append("")
        out.append(body.rstrip() or "ПУСТО — мерка не снята")
        out.append("")

    for path in (".github/pull_request_template.md", "CONTRIBUTING.md"):
        txt = fetch(f"{RAW}/ggml-org/llama.cpp/master/{path}", tok, raw_body=True)
        if txt is None:
            marks += 1
            continue
        TMP.joinpath(f"llama-{path.replace('/', '_')}.txt").write_text(txt, encoding="utf-8")
        sec(f"llama.cpp master: {path}", scrub(txt))

    pr = fetch(f"{API}/repos/ggml-org/llama.cpp/pulls/31850", tok)
    if pr:
        sec("Наш PR llama.cpp#31850 — тело целиком", scrub(pr.get("body") or ""))
    coms = fetch(f"{API}/repos/ggml-org/llama.cpp/pulls/31850/commits?per_page=100", tok)
    if coms:
        lines = []
        for c in coms:
            lines.append(f"### коммит {c['sha'][:10]}")
            lines.append("```")
            lines.append(scrub(c["commit"]["message"]).rstrip())
            lines.append("```")
        sec("llama.cpp#31850 — все сообщения коммитов", "\n".join(lines))
    else:
        marks += 1
    ic = fetch(f"{API}/repos/ggml-org/llama.cpp/issues/31850/comments?per_page=100", tok)
    if ic:
        lines = []
        for c in ic:
            lines.append(f"### [{(c.get('created_at') or '')[:16]}] {c['user']['login']}")
            lines.append(scrub(c.get("body") or "").rstrip())
            lines.append("")
        sec("llama.cpp#31850 — комментарии обсуждения целиком", "\n".join(lines))

    file_txt = fetch(f"{RAW}/Niko1221/Strata/main/CONTRIBUTING.md", tok, raw_body=True)
    if file_txt:
        TMP.joinpath("strata-CONTRIBUTING.md.txt").write_text(file_txt, encoding="utf-8")
        sec("Strata main: CONTRIBUTING.md", scrub(file_txt))
    else:
        marks += 1
    for n in (5466, 5467, 5468):
        p = fetch(f"{API}/repos/Niko1221/Strata/pulls/{n}", tok)
        if p:
            sec(f"Strata#{n} — тело PR целиком", scrub(p.get("body") or ""))
        else:
            marks += 1
    tpl = fetch(f"{API}/repos/Niko1221/Strata/contents/.github/PULL_REQUEST_TEMPLATE.md", tok)
    if tpl and tpl.get("content"):
        sec("Strata: .github/PULL_REQUEST_TEMPLATE.md",
            scrub(base64.b64decode(tpl["content"]).decode("utf-8", "replace")))
    dig = "\n".join(out)
    dst = SESS / f"pr-compliance-sources-{dt.date.today():%Y-%m-%d}.md"
    dst.write_text(dig, encoding="utf-8")
    TMP.joinpath("pr-compliance-sources-raw.json").write_text(json.dumps({"digest_len": len(dig)}, ensure_ascii=False),
                                                              encoding="utf-8")
    print(f"дайджест: {dst} строк {dig.count(chr(10)) + 1} байт {len(dig.encode('utf-8'))} провалов GET {marks}")
    return 1 if marks else 0


if __name__ == "__main__":
    raise SystemExit(main())
