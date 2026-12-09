"""Конвенция двуязычных документов в апстриме Niko1221/Strata (ветка main).

    python list_strata_bilingual_2026_11_08.py

Зачем: наши PR #5467 и #5468 несут по паре файлов - docs/research/<slug>.md и
docs/research/<slug>.ru.md. Если в main такой пары нет ни в одном документе, ревьюер
вправе попросить оставить один язык, и тогда это разрыв соответствия, который надо
закрыть до ready-статуса. Мера отвечает на три вопроса:
  1) есть ли в main каталог docs/research и какие файлы там лежат;
  2) сколько в docs файлов с суффиксом .ru.md и с суффиксом .en.md;
  3) есть ли рядом с каждым из наших двух slug-ов его языковой близнец.

Только GET дерева main. Ничего не отправляет. Сырой список - в E:\\tmp, дайджест - в сеансовый каталог.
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
SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
TMP = pathlib.Path(r"E:\tmp")
HDR = {"User-Agent": "bahooo22-local-probe", "Accept": "application/vnd.github+json"}
OURS = ("fa-attention", "super-chunk")


def token_from_git() -> str:
    r = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n", capture_output=True, text=True, timeout=30)
    for line in (r.stdout or "").splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip()
    return ""


def get(url: str, tok: str):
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
                return json.loads(r.read().decode("utf-8", "replace"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
            last = e
            if isinstance(e, urllib.error.HTTPError) and e.code == 404:
                return {"__404__": url}
    print(f"МЕРКА НЕ СНИТА: {url} -> {last}", file=sys.stderr)
    return None


def main() -> int:
    tok = token_from_git()
    print(f"токен длины {len(tok)} символов получен (значение не печатается)")
    tree = get(f"{API}/repos/Niko1221/Strata/git/trees/main?recursive=1", tok)
    if not isinstance(tree, dict) or "tree" not in tree:
        print("МЕРКА НЕ СНИТА: дерево main не получено", file=sys.stderr)
        return 1

    blobs = [t["path"] for t in tree["tree"] if t["type"] == "blob"]
    TMP.joinpath("strata-main-tree.txt").write_text("\n".join(blobs) + "\n", encoding="utf-8")

    docs = [p for p in blobs if p.startswith("docs/")]
    research = sorted(p for p in docs if p.startswith("docs/research/"))
    ru = sorted(p for p in docs if re.search(r"\.ru\.md$", p))
    en = sorted(p for p in docs if re.search(r"\.en\.md$", p))
    md = [p for p in docs if p.endswith(".md")]
    # пары: у файла без суффикса есть языковой близнец?
    stem = {re.sub(r"\.(ru|en)\.md$", "", p): p for p in md}
    paired = 0
    for p in md:
        base = re.sub(r"\.(ru|en)\.md$", "", p)
        if p == base + ".md" and (base + ".ru.md" in stem or base + ".en.md" in stem):
            paired += 1

    lines = [
        f"# Двуязычие документов в Niko1221/Strata main (снимок {dt.datetime.now():%Y-%m-%d %H:%M})",
        "",
        f"- blob-ов в дереве: {len(blobs)}, обрезано: {tree.get('truncated')}",
        f"- файлов в docs/: {len(docs)}, из них .md: {len(md)}",
        f"- файлов docs с суффиксом .ru.md: {len(ru)}",
        f"- файлов docs с суффиксом .en.md: {len(en)}",
        f"- базовых .md, у которых есть языковой близнец: {paired}",
        "",
        f"## docs/research ({len(research)})"]
    lines += [f"- {p}" for p in research] or ["- каталога docs/research в main нет"]
    lines += ["", f"## все .ru.md в docs ({len(ru)})"]
    lines += [f"- {p}" for p in ru] or ["- нет ни одного"]
    lines += ["", f"## все .en.md в docs ({len(en)})"]
    lines += [f"- {p}" for p in en] or ["- нет ни одного"]
    lines += ["", "## наши slug-и"]
    for slug in OURS:
        for want in (f"docs/research/{slug}.md", f"docs/research/{slug}.ru.md"):
            lines.append(f"- {want}: {'есть в main' if want in blobs else 'нет в main (добавляет наш PR)'}")

    dig = "\n".join(lines) + "\n"
    dst = SESS / f"strata-bilingual-docs-{dt.date.today():%Y-%m-%d}.md"
    dst.write_text(dig, encoding="utf-8")
    print(f"дайджест: {dst} строк {dig.count(chr(10))} байт {len(dig.encode('utf-8'))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
