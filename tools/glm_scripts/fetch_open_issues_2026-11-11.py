#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Выгрузка открытых issues апстрима через GitHub REST (urllib, без MCP и без токена).

Читает все страницы (до --pages), сохраняет полный список в JSON и отдельно — прошедшие
фильтр «относится к нашему стенду»: MoE/CPU-эксперты, 8 ГБ VRAM и учёт памяти, длинные окна,
KV-кванты, FA на квантованном KV, MTP, детерминизм, диагностика старта/OOM, Windows/CUDA.
Токен не нужен: репозитории публичные; без токена лимит 60 запросов в час, страниц берём мало.

Запуск: python -X utf8 fetch_open_issues_2026-11-11.py owner/repo ВЫХОД.json [--pages 5]
Коды: 0 выгрузка снята, 2 сеть/ответ не читаются.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import urllib.request

FILTER = [
    "moe", "n-cpu-moe", "n_cpu_moe", "expert", "offload", "vram", "memory", "oom",
    "out of memory", "context", "long context", "kv", "flash", "fa ", "mtp", "draft",
    "determinis", "temp=0", "temperature", "start", "crash", "windows", "cuda", "8 gb",
    "8gb", "quantiz", "quant", "prefill", "decode", "batch",
]


def main(argv) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("out", type=pathlib.Path)
    ap.add_argument("--pages", type=int, default=5)
    a = ap.parse_args(argv)
    items = []
    try:
        for page in range(1, a.pages + 1):
            url = ("https://api.github.com/repos/%s/issues?state=open&per_page=100"
                   "&sort=updated&direction=desc&page=%d" % (a.repo, page))
            req = urllib.request.Request(url, headers={
                "User-Agent": "strata-fork-check",
                "Accept": "application/vnd.github+json",
            })
            with urllib.request.urlopen(req, timeout=60) as r:
                batch = json.load(r)
            if not batch:
                break
            items.extend(batch)
            print("страница %d: %d записей (всего %d)" % (page, len(batch), len(items)))
            if len(batch) < 100:
                break
    except Exception as exc:                      # noqa: BLE001
        print("ПРОВАЛ МЕРЫ: %s" % exc)
        return 2
    out = []
    relevant = []
    for it in items:
        if "pull_request" in it:
            continue
        rec = {
            "number": it["number"],
            "title": it.get("title") or "",
            "updated_at": it.get("updated_at") or "",
            "created_at": it.get("created_at") or "",
            "labels": [x["name"] for x in it.get("labels") or []],
            "state": it.get("state"),
            "body": (it.get("body") or "")[:8000],
            "url": it.get("html_url") or "",
        }
        out.append(rec)
        text = (rec["title"] + " " + rec["body"]).lower()
        if any(w in text for w in FILTER):
            relevant.append(rec)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    rel_path = a.out.with_name(a.out.stem + "-relevant.json")
    rel_path.write_text(json.dumps(relevant, ensure_ascii=False, indent=1), encoding="utf-8")
    print("открытых issues: %d (без PR); прошли фильтр стенда: %d" % (len(out), len(relevant)))
    print("сохранено: %s и %s" % (a.out, rel_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
