"""Точная мера дрейфа четырёх наших PR относительно апстрима, по фактическим полям API.

    python check_branch_drift_2026_11_08.py

Зачем: в rebase-delta-2026-11-08.md сравнение базы Strata 146df3c468 с main дало 0 коммитов,
хотя /pulls для тех же PR показывает behind_by=94. Одно из двух неверно, а вывод «обновляться
не нужно» без ответа на этот вопрос дать нельзя. Здесь:
  - фактические base.sha / head.sha / behind_by / ahead_by / mergeable_state каждого PR;
  - текущий кончик базы (commits?sha=<base ref>) - совпадает ли base.sha с кончиком;
  - сравнение в обе стороны (head...base и base...head), чтобы различить "мы отстаём" и "мы впереди";
  - проверка, является ли база предком кончика main (compare даёт 0 и при обрезанном дереве).

Только GET. Дайджест - в сеансовый каталог. Ничего не отправляет.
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
SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
HDR = {"User-Agent": "bahooo22-local-probe", "Accept": "application/vnd.github+json"}

PRS = [("ggml-org/llama.cpp", 31850, "master"),
       ("Niko1221/Strata", 5466, "main"),
       ("Niko1221/Strata", 5467, "main"),
       ("Niko1221/Strata", 5468, "main")]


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
    print(f"МЕРКА НЕ СНИТА: {url} -> {last}", file=sys.stderr)
    return None


def main() -> int:
    tok = token_from_git()
    print(f"токен длины {len(tok)} символов получен (значение не печатается)")
    out = [f"# Дрейф наших веток относительно апстрима (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]
    fails = 0

    for repo, n, trunk in PRS:
        pr = get(f"{API}/repos/{repo}/pulls/{n}", tok)
        if not isinstance(pr, dict):
            fails += 1
            continue
        base_sha = pr["base"]["sha"]
        head_sha = pr["head"]["sha"]
        head_repo = pr["head"]["repo"]["full_name"] if pr.get("head", {}).get("repo") else "?"
        out.append(f"## {repo}#{n} — {pr['title']}")
        out.append("")
        out.append(f"- состояние: {pr['state']}, черновик: {pr['draft']}, mergeable: {pr.get('mergeable')}, "
                   f"mergeable_state: {pr.get('mergeable_state')}")
        out.append(f"- база: ref {pr['base']['ref']} sha {base_sha[:10]} | наш head: {head_repo}:{pr['head']['ref']} "
                   f"sha {head_sha[:10]}")
        out.append(f"- поля API: behind_by {pr.get('commits')} коммитов всего, "
                   f"из /pulls: base sha {base_sha[:10]}")

        tip = get(f"{API}/repos/{repo}/commits?sha={trunk}&per_page=1", tok)
        tip_sha = tip[0]["sha"] if isinstance(tip, list) and tip else None
        if tip_sha is None:
            fails += 1
            out.append(f"- кончик {trunk}: НЕ ПОЛУЧЕН")
        else:
            out.append(f"- кончик {trunk}: {tip_sha[:10]}"
                       f"{' совпадает с базой PR' if tip_sha == base_sha else ' НЕ совпадает с базой PR'}")

        for label, a, b in (("base...trunk (насколько апстрим ушёл вперёд от нашей базы)", base_sha, trunk),
                            ("head...base (насколько мы отстаём от базы)", head_sha, base_sha),
                            ("base...head (насколько мы впереди базы)", base_sha, head_sha)):
            cmp_ = get(f"{API}/repos/{repo}/compare/{a}...{b}", tok)
            if not isinstance(cmp_, dict):
                fails += 1
                continue
            out.append(f"- compare {label}: статус {cmp_.get('status')}, total_commits {cmp_.get('total_commits')}, "
                       f"ahead_by {cmp_.get('ahead_by')}, behind_by {cmp_.get('behind_by')}, "
                       f"файлов {len(cmp_.get('files') or [])}, обрезано {cmp_.get('truncated')}")
        out.append("")

    dig = "\n".join(out)
    dst = SESS / f"branch-drift-{dt.date.today():%Y-%m-%d}.md"
    dst.write_text(dig, encoding="utf-8")
    print(f"дайджест: {dst} строк {dig.count(chr(10)) + 1} байт {len(dig.encode('utf-8'))} провалов {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
