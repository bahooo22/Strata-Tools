#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Мера: новые issues и pull request в апстримах плюс всё, где поминают нас.

Зачем: апстримы живут своей жизнью, а отвечать надо по фактам, а не по ощущению. Мера снимает
четыре независимых среза одним прогоном и различает «новых» (создан после границы) и
«оживших» (создан раньше, но обновлён после границы):

1. `repos/<апстрим>/issues` - состояние all, страница за страницей; порог даты снизу.
2. Релевантность нашей конфигурации - темы берутся импортом из прежнего фильтра, копии словаря
   в этом файле нет: правка тем в фильтре автоматически доходит сюда.
3. Упоминания нас - поиск по identifiers: ник, логин, имя комплекта, имя папки стенда, номера
   наших обсуждений. Отдельно по каждому апстриму и отдельнно по всему GitHub.
4. Таймлайны наших обсуждений - события `cross-referenced` и `referenced`: кто поставил ссылку
   на наш pull request или issue и откуда.
5. Свежие форки апстримов - кто ответвился после границы.

Лимит поиска по GitHub - 30 запросов в минуту с токеном, поэтому между поисковыми вызовами
пауза. Коды: 0 - все срезы сняты, 1 - срезы сняты и по кому-то есть содержательные находки,
2 - проверка не состоялась (хотя бы один запрос упал или вход пуст).

Запуск: python -X utf8 kit498_upstream_new_issues_and_mentions_2026-11-13.py \
            --since 2026-11-11 --out E:/tmp/upstream-mentions-2026-11-13.md
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import pathlib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"
FILTER_PATH = ("E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/"
               "filter_issues_2026-11-11.py")
UPSTREAMS = ["Niko1221/Strata", "ggml-org/llama.cpp"]
# Наши обсуждения: три pull request в Страте, два issue-репорта, один pull request в llama.cpp
# и два issue, где мы отвечали.
OURS = {
    "Niko1221/Strata": [5466, 5467, 5468, 5464, 5465, 5391, 5448, 5069],
    "ggml-org/llama.cpp": [31850],
}
# Что ищем в чужих текстах: логин, ник, имя комплекта, имя папки стенда.
NAMES = ["bahooo22", "BaHooo", "gpu-infer-kit", "Strata-3060Ti", "strata-q36"]
PAGE_STOP = 6


def token() -> str:
    import subprocess
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    return ""


class Dead:
    """Счётчик несостоявшихся запросов: без него пустой срез читался бы как «находок нет»."""

    def __init__(self) -> None:
        self.reasons: list[str] = []

    def add(self, what: str, exc: BaseException | str) -> None:
        self.reasons.append("%s: %s" % (what, exc))


def get(url: str, tok: str) -> object:
    req = urllib.request.Request(url, headers={"User-Agent": "strata-kit-ci/1.0",
                                              "Accept": "application/vnd.github+json"})
    if tok:
        req.add_header("Authorization", "token " + tok)
    with urllib.request.urlopen(req, timeout=90) as resp:
        return json.load(resp)


def load_topics():
    spec = importlib.util.spec_from_file_location("kit_filter_issues", FILTER_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.TOPICS, mod.FOREIGN


def rel_hits(topics, foreign, text: str):
    low = text.lower()
    hits = [k for k, words in topics.items() if any(w in low for w in words)]
    off = [w for w in foreign if w in low]
    return hits, off


def list_since(repo, since, tok, dead, topics, foreign):
    items, page = [], 1
    while page <= PAGE_STOP:
        url = ("%s/repos/%s/issues?state=all&per_page=100&sort=created&direction=desc"
               "&page=%d" % (API, repo, page))
        try:
            batch = get(url, tok)
        except Exception as exc:                                    # noqa: BLE001
            dead.add("список %s стр.%d" % (repo, page), exc)
            return []
        if not batch:
            break
        items.extend(batch)
        if batch[-1].get("created_at", "")[:10] < since or len(batch) < 100:
            break
        page += 1
    fresh, revived = [], []
    for it in items:
        created = (it.get("created_at") or "")[:10]
        updated = (it.get("updated_at") or "")[:10]
        if created >= since:
            fresh.append(brief(it, topics, foreign))
        elif updated >= since:
            revived.append(brief(it, topics, foreign))
    return fresh, revived, len(items)


def brief(it, topics, foreign):
    text = (it.get("title") or "") + " " + (it.get("body") or "")[:4000]
    hits, off = rel_hits(topics, foreign, text)
    return {"number": it["number"],
            "kind": "PR" if "pull_request" in it else "issue",
            "state": it.get("state"),
            "created": (it.get("created_at") or "")[:10],
            "updated": (it.get("updated_at") or "")[:10],
            "author": (it.get("user") or {}).get("login"),
            "topics": hits, "foreign": off,
            "comments": it.get("comments"),
            "title": (it.get("title") or "")[:120],
            "url": it.get("html_url")}


def search(query, tok, dead, what, per_page=30):
    time.sleep(2.5)
    url = "%s/search/issues?q=%s&per_page=%d" % (
        API, urllib.parse.quote(query), per_page)
    try:
        body = get(url, tok)
    except Exception as exc:                                        # noqa: BLE001
        dead.add(what, exc)
        return None
    return {"total": body.get("total_count"), "items": [brief(i, {}, []) for i in body.get("items", [])]}


def timeline(repo, number, tok, dead):
    url = "%s/repos/%s/issues/%d/timeline?per_page=100" % (API, repo, number)
    try:
        events = get(url, tok)
    except Exception as exc:                                        # noqa: BLE001
        dead.add("таймлайн %s#%d" % (repo, number), exc)
        return []
    refs = []
    for ev in events if isinstance(events, list) else []:
        kind = ev.get("event")
        if kind in ("cross-referenced", "referenced", "connected", "mentioned", "subscribed"):
            src = (ev.get("source") or {}).get("issue") or {}
            refs.append({"event": kind,
                         "who": (ev.get("actor") or {}).get("login"),
                         "at": (ev.get("created_at") or "")[:10],
                         "from": src.get("html_url") or ev.get("commit_id"),
                         "title": (src.get("title") or "")[:80]})
    return refs


def new_forks(repo, since, tok, dead):
    url = "%s/repos/%s/forks?sort=newest&per_page=30" % (API, repo)
    try:
        body = get(url, tok)
    except Exception as exc:                                        # noqa: BLE001
        dead.add("форки %s" % repo, exc)
        return []
    out = []
    for f in body if isinstance(body, list) else []:
        created = (f.get("created_at") or "")[:10]
        if created >= since:
            owner = (f.get("owner") or {}).get("login")
            out.append({"full": f.get("full_name"), "created": created,
                        "stars": f.get("stargazers_count"), "owner": owner,
                        "ours": owner == "bahooo22"})
    return out


def line(rec):
    tag = ",".join(rec["topics"]) or "-"
    return ("| %s | #%s | %s | %s | %s | %s | %s | %s |"
            % (rec["kind"], rec["number"], rec["state"], rec["created"], rec["updated"],
               rec["author"], tag, rec["title"]))


def main(argv) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--raw", default="E:/tmp/upstream-mentions-2026-11-13.json")
    a = ap.parse_args(argv)
    if not pathlib.Path(FILTER_PATH).is_file():
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет фильтра тем %s" % FILTER_PATH)
        return 2
    tok = token()
    print("токен: %s" % ("есть (%d симв.)" % len(tok) if tok else "НЕТ - лимит 60/час"))
    topics, foreign = load_topics()
    dead = Dead()
    data = {"since": a.since, "repos": {}, "mentions": {}, "timelines": {}, "forks": {},
            "dead": []}
    out = ["# Апстримы: новое и упоминания нас (с %s)" % a.since, ""]
    findings = 0

    for repo in UPSTREAMS:
        res = list_since(repo, a.since, tok, dead, topics, foreign)
        if not res:
            continue
        fresh, revived, scanned = res
        data["repos"][repo] = {"fresh": fresh, "revived": revived, "scanned": scanned}
        rel = [r for r in fresh if r["topics"]]
        findings += len(rel)
        out += ["## %s: создано после границы" % repo,
                "", "просмотрено записей=%d, создано=%d (из них по темам стенда=%d), оживило переписку=%d"
                % (scanned, len(fresh), len(rel), len(revived)), "",
                "| тип | номер | состояние | создан | обновлён | автор | темы | заголовок |",
                "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        for rec in sorted(rel, key=lambda r: -len(r["topics"])) + \
                [r for r in fresh if not r["topics"]]:
            out.append(line(rec))
        out.append("")

    out += ["## Упоминания нас в чужих текстах", ""]
    for repo in UPSTREAMS:
        for name in NAMES:
            q = 'repo:%s "%s" in:comments,body' % (repo, name)
            got = search(q, tok, dead, "поиск %s в %s" % (name, repo))
            if got is None:
                continue
            key = "%s / %s" % (repo, name)
            data["mentions"][key] = got
            if got["total"]:
                findings += got["total"]
            out.append("### %s — всего %s" % (key, got["total"]))
            for rec in got["items"][:8]:
                out.append(line(rec))
            out.append("")
    for name in NAMES:
        got = search('"%s" is:issue' % name, tok, dead, "общий поиск %s" % name)
        if got is None:
            continue
        data["mentions"]["весь GitHub / %s" % name] = got
        out.append("### весь GitHub — «%s»: всего %s" % (name, got["total"]))
        for rec in got["items"][:8]:
            out.append(line(rec))
        out.append("")

    out += ["## Кто ссылается на наши обсуждения", ""]
    for repo, numbers in OURS.items():
        for n in numbers:
            refs = timeline(repo, n, tok, dead)
            data["timelines"]["%s#%d" % (repo, n)] = refs
            external = [r for r in refs if r["event"] in ("cross-referenced", "referenced",
                                                          "connected")
                        and r["who"] != "bahooo22"]
            if external:
                findings += len(external)
            out.append("### %s#%d — событий %d, чужих ссылок %d"
                       % (repo, n, len(refs), len(external)))
            for r in external[:8]:
                out.append("- %s от %s %s: %s" % (r["event"], r["who"], r["at"], r["from"]))
            out.append("")

    out += ["## Свежие форки апстримов", ""]
    for repo in UPSTREAMS:
        forks = new_forks(repo, a.since, tok, dead)
        data["forks"][repo] = forks
        mine = [f for f in forks if f["ours"]]
        out.append("### %s — новых форков с %s: %d (наши: %d)" % (repo, a.since, len(forks), len(mine)))
        for f in forks[:12]:
            out.append("- %s создан %s, звёзд %s" % (f["full"], f["created"], f["stars"]))
        out.append("")

    data["dead"] = dead.reasons
    pathlib.Path(a.raw).write_text(json.dumps(data, ensure_ascii=False, indent=1),
                                   encoding="utf-8")
    out.append("## Вердикт")
    out.append("")
    out.append("создано и оживило: %d записей просмотрено по %d апстримам; содержательных "
               "находок=%d; несостоявшихся запросов=%d"
               % (sum(len(v["fresh"]) + len(v["revived"]) for v in data["repos"].values()),
                  len(UPSTREAMS), findings, len(dead.reasons)))
    for r in dead.reasons[:8]:
        out.append("- не состоялось: %s" % r)
    text = "\n".join(out) + "\n"
    pathlib.Path(a.out).write_text(text, encoding="utf-8")
    print(text[-1200:])
    print("байт=%d строк=%d -> %s" % (len(text.encode("utf-8")), text.count("\n") + 1, a.out))
    print("первичник: %s" % a.raw)
    if dead.reasons:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: есть несостоявшиеся запросы (%d)" % len(dead.reasons))
        return 2
    print("ВЕРДИКТ: все срезы сняты")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
