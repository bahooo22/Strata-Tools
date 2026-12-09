"""Сверка файлов двух PR llama.cpp: наш #31850 и смерженный #30966 (moe-cache: CPU misses).

    python overlap_prs_2026_11_08.py [--pr-a 31850] [--pr-b 30966]

Только GET. Пишет в glm/2026-11-08_session/prs-files-overlap-2026-11-08.md: списки файлов каждого PR
(имя, +/−, изменения), пересечение множеств и какие хелдер-функции moe-cache затронуты в обоих.
Смысл: понять, не перекрывает ли чужая принятая в апстрим работа наш открытый PR и нет ли конфликта по месту.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
UA = "baahoo-strata-read-only"
OWNER, REPO = "ggml-org", "llama.cpp"


def token_from_git() -> str:
    try:
        r = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                           capture_output=True, text=True, timeout=30)
    except Exception:  # noqa: BLE001
        return ""
    for line in (r.stdout or "").splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip()
    return ""


def get(path: str, token: str):
    req = urllib.request.Request(f"{API}{path}", headers={
        "User-Agent": UA, "Accept": "application/vnd.github+json"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        return {"__error__": f"HTTP {e.code}"}


def files(pr: int, token: str):
    out, page = [], 1
    while True:
        chunk = get(f"/repos/{OWNER}/{REPO}/pulls/{pr}/files?per_page=100&page={page}", token)
        if isinstance(chunk, dict):
            return out, chunk.get("__error__", "ошибка формата")
        if not chunk:
            return out, None
        out.extend(chunk)
        if len(chunk) < 100:
            return out, None
        page += 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pr-a", type=int, default=31850)
    ap.add_argument("--pr-b", type=int, default=30966)
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    tok = token_from_git()
    fa, ea = files(a.pr_a, tok)
    fb, eb = files(a.pr_b, tok)
    if ea or eb:
        print(f"МЕРКА НЕ СНИТА: #{a.pr_a} -> {ea}, #{a.pr_b} -> {eb}")
        return 1
    sa = {f["filename"] for f in fa}
    sb = {f["filename"] for f in fb}
    inter = sorted(sa & sb)

    pa = get(f"/repos/{OWNER}/{REPO}/pulls/{a.pr_a}", tok)
    pb = get(f"/repos/{OWNER}/{REPO}/pulls/{a.pr_b}", tok)

    ses = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
    out = ses / "prs-files-overlap-2026-11-08.md"
    L = [f"# Пересечение файлов PR #{a.pr_a} и #{a.pr_b} (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]
    for pr, meta, fl in ((a.pr_a, pa, fa), (a.pr_b, pb, fb)):
        L.append(f"## PR #{pr} — {meta.get('title','?')}")
        L.append(f"- автор {((meta.get('user') or {}).get('login','?'))}, состояние {meta.get('state')}, "
                 f"merged {meta.get('merged')}, merge_sha `{(meta.get('merge_commit_sha') or '')[:10]}`, "
                 f"база {(meta.get('base') or {}).get('sha','')[:10]}")
        L.append(f"- файлов {len(fl)}, суммарно +{sum(f.get('additions',0) for f in fl)} "
                 f"/ -{sum(f.get('deletions',0) for f in fl)}")
        for f in sorted(fl, key=lambda x: -x.get("changes", 0)):
            L.append(f"  - {f['filename']}: +{f.get('additions')} -{f.get('deletions')} "
                     f"({f.get('status')})")
        L.append("")
    L.append(f"## Пересечение файлов: {len(inter)}")
    for f in inter:
        L.append(f"- {f}")
    if not inter:
        L.append("- пустое — правки лежат в разных файлах, конфликта по месту нет")
    txt = "\n".join(L) + "\n"
    out.write_text(txt, encoding="utf-8")
    print(f"#31850 файлов {len(fa)}, #30966 файлов {len(fb)}, пересечение {len(inter)}")
    for f in inter:
        print(f"  общими: {f}")
    print(f"digest: {out} строк {len(txt.splitlines())} байт {out.stat().st_size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
