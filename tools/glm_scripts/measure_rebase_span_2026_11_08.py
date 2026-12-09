"""Полное расстояние от вершины каждой нашей ветки до кончика апстрима и что сдвинулось в наших файлах.

    python measure_rebase_span_2026_11_08.py

Зачем: rebase-delta-2026-11-08.md сравнивал базу PR с main и для Strata получил ноль - потому что
кончик main и есть база 146df3c468, а отставание сидит в нашей ветке (merge-base старше кончика на
94 коммита). branch-drift-2026-11-08.md это показал, но не показал СОДЕРЖИМОЕ дельты. Здесь сравниваем
head каждой ветки напрямую с кончиком апстрима:

    compare/{head_sha}...{master|main}

и для каждого PR печатаем: число коммитов, которые надо перешагнуть, файлы дельты, пересечение дельты
со списком файлов самого PR, и фрагменты патча по этим пересекающимся файлам - то, из-за чего rebase
даст конфликт или потребует пересъёмки замеров.

Только GET. Дайджест - в сеансовый каталог, сырьё - в E:\\tmp.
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
import urllib.parse
import urllib.request

API = "https://api.github.com"
SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
TMP = pathlib.Path(r"E:\tmp")
HDR = {"User-Agent": "bahooo22-local-probe", "Accept": "application/vnd.github+json"}
CJK = re.compile("[\\u3040-\\u30ff\\u3400-\\u4dbf\\u4e00-\\u9fff\\uf900-\\ufaff\\uff00-\\uffef]")

PRS = [("ggml-org/llama.cpp", 31850, "master"),
       ("Niko1221/Strata", 5466, "main"),
       ("Niko1221/Strata", 5467, "main"),
       ("Niko1221/Strata", 5468, "main")]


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


def get(url: str, tok: str):
    hdr = dict(HDR)
    if tok:
        hdr["Authorization"] = f"Bearer {tok}"
    req = urllib.request.Request(url, headers=hdr)
    last = None
    for wait in (0, 2, 5, 10, 20, 40):
        if wait:
            time.sleep(wait)
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
            last = e
    print(f"МЕРКА НЕ СНИТА: {url} -> {last}", file=sys.stderr)
    return None


def main() -> int:
    tok = token_from_git()
    print(f"токен длины {len(tok)} символов получен (значение не печатается)")
    out = [f"# Расстояние до апстрима от вершин наших веток (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]
    fails = 0

    for repo, n, trunk in PRS:
        pr = get(f"{API}/repos/{repo}/pulls/{n}", tok)
        files = get(f"{API}/repos/{repo}/pulls/{n}/files?per_page=100", tok)
        if not isinstance(pr, dict) or not isinstance(files, list):
            fails += 1
            continue
        ours = {f["filename"] for f in files}
        head_sha = pr["head"]["sha"]
        cmp_ = get(f"{API}/repos/{repo}/compare/{head_sha}...{trunk}", tok)
        if not isinstance(cmp_, dict):
            fails += 1
            continue
        cfiles = cmp_.get("files") or []
        inter = [f for f in cfiles if f["filename"] in ours]
        commits = cmp_.get("commits") or []

        out.append(f"## {repo}#{n} - {pr['title']}")
        out.append("")
        out.append(f"- вершина {pr['head']['ref']} = {head_sha[:10]}, кончик {trunk} = "
                   f"{(commits[-1]['sha'][:10] if commits else '?')}")
        out.append(f"- сравнение head...{trunk}: статус {cmp_.get('status')}, надо перешагнуть коммитов "
                   f"{cmp_.get('total_commits')}, файлов в дельте {len(cfiles)}, дерево обрезано {cmp_.get('truncated')}")
        out.append(f"- файлов у PR {len(ours)}: " + ", ".join(sorted(ours)))
        out.append(f"- дельта задевает файлы PR: {len(inter)}"
                   + ((", ".join(f["filename"] for f in inter)) if inter else " (ни одного - чистый rebase по файлам)"))
        TMP.joinpath(f"span-{repo.replace('/', '_')}-{n}.json").write_text(
            json.dumps({"commits": [{"sha": c["sha"], "msg": c["commit"]["message"].splitlines()[0]} for c in commits]},
                       ensure_ascii=False, indent=1), encoding="utf-8")

        if inter:
            out.append("")
            out.append("### что апстрим изменил в наших файлах")
            for f in inter:
                out.append(f"#### {f['filename']} (+{f.get('additions')} / -{f.get('deletions')}, статус {f.get('status')})")
                out.append("```diff")
                out.append(scrub(f.get("patch") or "").rstrip()[:5000])
                out.append("```")
        # коммиты дельты, задевающие наши файлы, ищем только когда их немного - иначе compare уже дал список файлов
        if commits and len(commits) <= 40:
            hits = []
            for c in commits:
                cm = get(f"{API}/repos/{repo}/commits/{c['sha']}", tok)
                if not isinstance(cm, dict):
                    fails += 1
                    continue
                touched = [f["filename"] for f in (cm.get("files") or []) if f["filename"] in ours]
                if touched:
                    hits.append(f"- {c['sha'][:10]} {c['commit']['message'].splitlines()[0][:85]} -> {', '.join(touched)}")
            out.append("")
            out.append("### коммиты дельты по одному (только задевающие наши файлы)")
            out.extend(hits or ["- ни один коммит дельты не трогает наши файлы"])
        elif commits:
            out.append("")
            out.append(f"- коммитов дельты {len(commits)}: покоммитная разметка пропущена (больше 40), "
                       "файлы дельты выше полны в пределах лимита API")
        out.append("")

    dig = "\n".join(out)
    dst = SESS / f"rebase-span-{dt.date.today():%Y-%m-%d}.md"
    dst.write_text(dig, encoding="utf-8")
    print(f"дайджест: {dst} строк {dig.count(chr(10)) + 1} байт {len(dig.encode('utf-8'))} провалов {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
