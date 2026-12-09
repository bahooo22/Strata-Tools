# -*- coding: utf-8 -*-
"""Распаковывает список файлов из артефакта dist-* зелёного релизного прогона и считает пакеты.

Нужно потому, что позиция «публикация релиза форка по тегу» в памяти закрыта фразой «rc=0, 6 пакетов»,
а носителя этой шестёрки нет. Живой снимок D231 показал: единственный тег-прогон (`v1.1.0`, 23.10) УПАЛ,
а зелёные прогоны release - два ручных dispatch на ветке `pr/4-rig-ci-release` с sha `e313f2e`, чей
release.yml побайтово совпадает с текущим tip pr/4 `5a6bc8a`. Значит проверяемое утверждение звучит так:
«что именно собралось в артефакте того прогона». Это и меряется - поимённо, из самого архива.

Токен уходит только на api.github.com: archive_download_url отдаёт 302 на blob-хранилище, и второй запрос
идёт без Authorization (подпись в URL), иначе секрет уехал бы на чужой хост.

Запуск: python xsw_release_artifact_contents_2026-11-29.py [--run <run_id>]
Только чтение.
"""
from __future__ import annotations

import io
import json
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile

API = "https://api.github.com"
FORK = "bahooo22/xswitcher"
RUN = "45071778215"   # последний успешный release-dispatch, снят в D231


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_TOK = None


def token():
    global _TOK
    if _TOK is None:
        out = subprocess.run(["git", "credential", "fill"],
                             input="protocol=https\nhost=github.com\n\n",
                             capture_output=True, text=True).stdout
        _TOK = next((l.split("=", 1)[1] for l in out.splitlines() if l.startswith("password=")), "")
    return _TOK


def api(path):
    req = urllib.request.Request(API + "/" + path.lstrip("/"),
                                 headers={"User-Agent": "xsw-dist/1.0",
                                          "Accept": "application/vnd.github+json"})
    tok = token()
    if tok:
        req.add_header("Authorization", "token " + tok)
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=120) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace") or "null")
    except urllib.error.HTTPError as e:
        return e.code, (e.read().decode("utf-8", "replace") or "")[:200]


def listing(run_id):
    code, art = api("repos/%s/actions/runs/%s/artifacts?per_page=100" % (FORK, run_id))
    if code != 200:
        print("ОТКАЗ: список артефактов HTTP %s %s" % (code, str(art)[:120]))
        return 1
    items = art.get("artifacts") or []
    print("артефактов у прогона %s: %d" % (run_id, len(items)))
    if not items:
        print("ОТКАЗ: у прогона нет артефактов - считать пакеты не с чего")
        return 1
    total_pkgs = 0
    for a in items:
        print("  имя=%s размер=%d байт expired=%s"
              % (a.get("name"), a.get("size_in_bytes"), a.get("expired")))
        loc = None
        rel = a.get("archive_download_url", "").replace(API + "/", "")
        req = urllib.request.Request(API + "/" + rel,
                                     headers={"User-Agent": "xsw-dist/1.0",
                                              "Accept": "application/vnd.github+json"})
        tok = token()
        if tok:
            req.add_header("Authorization", "token " + tok)
        try:
            urllib.request.build_opener(NoRedirect).open(req, timeout=120)
        except urllib.error.HTTPError as e:
            if e.code == 302:
                loc = e.headers.get("Location")
            else:
                print("    ОТКАЗ: HTTP %s на запрос архива" % e.code)
                return 1
        if not loc:
            print("    ОТКАЗ: редирект без Location")
            return 1
        print("    редирект на хост: %s (без токена)" % urllib.parse.urlparse(loc).netloc)
        data = b""
        try:
            with urllib.request.urlopen(urllib.request.Request(
                    loc, headers={"User-Agent": "xsw-dist/1.0"}), timeout=300) as r:
                data = r.read()
        except Exception as e:
            print("    ОТКАЗ: выгрузка архива %s" % type(e).__name__)
            return 1
        try:
            zf = zipfile.ZipFile(io.BytesIO(data))
            names = zf.namelist()
        except Exception as e:
            print("    ОТКАЗ: архив не читается как zip (%s), байт=%d" % (type(e).__name__, len(data)))
            return 1
        print("    файлов в архиве: %d" % len(names))
        pkgs = [n for n in names if n.endswith((".deb", ".rpm", ".tar.gz", ".apk"))]
        others = [n for n in names if n not in pkgs]
        for n in sorted(pkgs):
            print("      ПАКЕТ %s" % n)
        for n in sorted(others):
            print("     служебн %s" % n)
        print("    пакетов: %d, служебных: %d" % (len(pkgs), len(others)))
        total_pkgs += len(pkgs)
    print("\nитог: пакетов в артефактах прогона %s = %d" % (run_id, total_pkgs))
    return 0


def selftest() -> int:
    """Контрпроверка: счётчик обязан различать deb/rpm/tar.gz и не считать ими logo.png."""
    names = ["xswitcher_1.0.0_amd64.deb", "xswitcher-1.0.0.x86_64.rpm",
             "xswitcher_1.0.0_linux_amd64.tar.gz", "checksums.txt", "logo.png"]
    pkgs = [n for n in names if n.endswith((".deb", ".rpm", ".tar.gz", ".apk"))]
    print("контрпроверка: из %d имён пакетов %d (ожидалось 3), список %s"
          % (len(names), len(pkgs), pkgs))
    print("итог: %s" % ("мерка живая" if len(pkgs) == 3 else "МЕРКА ЛОЖНАЯ"))
    return 0 if len(pkgs) == 3 else 1


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--selftest" in sys.argv:
        return selftest()
    args = sys.argv[1:]
    run_id = args[args.index("--run") + 1] if "--run" in args else RUN
    return listing(run_id)


if __name__ == "__main__":
    sys.exit(main())
