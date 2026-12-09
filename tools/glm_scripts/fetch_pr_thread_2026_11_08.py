"""Вытягивает обсуждение PR ggml-org/llama.cpp#30966 через GitHub REST (urllib, без gh CLI).

    python fetch_pr_thread_2026_11_08.py [--owner ggml-org] [--repo llama.cpp] [--pr 30966]

Пишет два файла:
  E:/tmp/pr<N>-thread-raw.json                — дословный ответ API (рабочее место, не хранилище);
  glm/<сегодня>/pr<N>-thread-digest.md         — выжимка по-русски: заголовок PR, ревью, комментарии
                                                 с автором, датой и адресом path:line. Иероглифы
                                                 в чужих текстах заменяются пометкой [CJK n] и
                                                 переводятся вручную в самом документе.

Ничего не отправляет и не комментирует: только GET.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
UA = "strata-3060ti-read-only"
CJK = re.compile(r"[\u3000-\u30ff\u31f0-\u31ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")


def token_from_git() -> str:
    """Токен из git credential, если не передан. Не печатать и не сохранять нигде, кроме памяти процесса."""
    import subprocess
    try:
        r = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                           capture_output=True, text=True, timeout=30)
    except Exception:  # noqa: BLE001
        return ""
    for line in (r.stdout or "").splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip()
    return ""


def get(path: str, token: str = "", tries: int = 4):
    req = urllib.request.Request(f"{API}{path}", headers={
        "User-Agent": UA,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            last = e
            # 5xx и 403 по лимиту — пробуем ещё; 404 — смысла нет
            if e.code == 404 or (e.code == 403 and i == tries - 1):
                raise
            import time
            time.sleep(2 * (i + 1))
        except (urllib.error.URLError, TimeoutError) as e:
            last = e
            import time
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"GET {path}: исчерпаны попытки {tries}: {last}")


def pages(path: str, token: str = "") -> list[dict]:
    out, page = [], 1
    while True:
        chunk = get(f"{path}&per_page=100&page={page}", token)
        if not isinstance(chunk, list) or not chunk:
            return out
        out.extend(chunk)
        if len(chunk) < 100:
            return out
        page += 1


def scrub(s: str) -> str:
    """Иероглифы в чужом тексте не должны попадать в наш артефакт; ставим мерку вместо них.

    Чужие тела приходят с CRLF и одиночными CR: из-за этого мерка в текстовом режиме
    (gate_artifact) расходится с посимвольной (wc), поэтому переводы нормализуем сразу здесь.
    """
    n = 0
    def rep(m):
        nonlocal n
        n += len(m.group(0))
        return f"[CJK {len(m.group(0))}]"
    out = CJK.sub(rep, (s or "").replace("\r\n", "\n").replace("\r", "\n"))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--owner", default="ggml-org")
    ap.add_argument("--repo", default="llama.cpp")
    ap.add_argument("--pr", type=int, default=30966)
    ap.add_argument("--token", default="")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    base = f"/repos/{a.owner}/{a.repo}/pulls/{a.pr}"
    if not a.token:
        a.token = token_from_git()
    print(f"токен: {'есть (' + str(len(a.token)) + ' симв.)' if a.token else 'нет — анонимный GET'}")
    pr = get(base, a.token)
    reviews = pages(f"{base}/reviews?", a.token)
    # комментарии к строкам кода живут на /pulls/N/comments, обсуждение PR — на /issues/N/comments
    try:
        review_comments = pages(f"{base}/comments?", a.token)
    except Exception as e:  # noqa: BLE001
        review_comments = []
        print(f"warn: /pulls/{a.pr}/comments: {e}")
    try:
        issue_comments = pages(f"/repos/{a.owner}/{a.repo}/issues/{a.pr}/comments?", a.token)
    except Exception as e:  # noqa: BLE001
        issue_comments = []
        print(f"warn: /issues/{a.pr}/comments: {e}")

    tmp = pathlib.Path(r"E:\tmp")
    raw = tmp / f"pr{a.pr}-thread-raw.json"
    raw.write_text(json.dumps({
        "pr": pr, "reviews": reviews,
        "review_comments": review_comments, "issue_comments": issue_comments,
    }, ensure_ascii=False, indent=1), encoding="utf-8")

    ses = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm") / f"{dt.date.today():%Y-%m-%d}_session"
    ses.mkdir(parents=True, exist_ok=True)
    dig = ses / f"pr{a.pr}-thread-digest.md"

    L = []
    L.append(f"# {a.owner}/{a.repo} PR #{a.pr} — нить обсуждения (снимок {dt.datetime.now():%Y-%m-%d %H:%M})")
    L.append("")
    L.append(f"- заголовок: {scrub(pr.get('title',''))}")
    L.append(f"- автор: {(pr.get('user') or {}).get('login','?')}, состояние: {pr.get('state','?')}, "
             f"merged: {pr.get('merged')}, черновик: {pr.get('draft')}")
    L.append(f"- ветка: {pr.get('head',{}).get('ref','?')} -> base {pr.get('base',{}).get('ref','?')}, "
             f"коммитов {pr.get('commits','?')}, изменений {pr.get('changed_files','?')}, "
             f"+{pr.get('additions','?')} / -{pr.get('deletions','?')}")
    L.append(f"- URL: {pr.get('html_url','?')}")
    L.append("")
    L.append(f"## Описание PR (дословно, иероглифы помечены [CJK n])")
    L.append("")
    L.append(scrub(pr.get("body") or "(пусто)"))
    L.append("")
    L.append(f"## Ревью ({len(reviews)})")
    for r in reviews:
        L.append(f"- [{(r.get('submitted_at') or '')[:16]}] {(r.get('user') or {}).get('login','?')} — "
                 f"{r.get('state')}: {scrub(r.get('body') or '').strip()[:600]}")
    L.append("")
    L.append(f"## Комментарии к коду ({len(review_comments)})")
    for c in review_comments:
        loc = f"{c.get('path','?')}:{c.get('line') or c.get('original_line','?')}"
        L.append(f"### [{(c.get('created_at') or '')[:16]}] {(c.get('user') or {}).get('login','?')} на {loc}")
        L.append(f"идея: {c.get('html_url','?')}")
        L.append("")
        L.append(scrub(c.get("body") or "").strip())
        L.append("")
    L.append(f"## Комментарии к PR ({len(issue_comments)})")
    for c in issue_comments:
        L.append(f"### [{(c.get('created_at') or '')[:16]}] {(c.get('user') or {}).get('login','?')}")
        L.append(f"идея: {c.get('html_url','?')}")
        L.append("")
        L.append(scrub(c.get("body") or "").strip())
        L.append("")

    txt = "\n".join(L) + "\n"
    dig.write_text(txt, encoding="utf-8")
    print(f"raw: {raw}  байт {raw.stat().st_size}")
    print(f"digest: {dig}  строк {len(txt.splitlines())}  байт {dig.stat().st_size}")
    print(f"счётчики: ревью {len(reviews)}, к коду {len(review_comments)}, к PR {len(issue_comments)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
