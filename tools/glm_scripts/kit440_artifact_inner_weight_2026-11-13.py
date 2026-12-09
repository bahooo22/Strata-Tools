#!/usr/bin/env python3
"""Вес комплекта ВНУТРИ артефакта прогона - разбор диапазонными запросами.

Зачем: в README-паре стоит «архив комплекта прогона №6 (43388763285) весит 852 155 223
байта», при этом сам артефакт прогона отдаётся API как 850 185 286 байт. Артефакт меньше
обещанного внутреннего файла быть не может, поэтому нужна не оценка, а первичник:
незапечённый размер `gpu-infer-kit-*.zip` из центрального каталога артефакта.

Скачивать ~830 МиБ не нужно: берём заголовок, EOCD и центральный каталог тремя
Range-запросами. Разбор импортируется из приёмки ассета, чтобы две меры не разъезжались.

Знак артефакта отдаётся по 302 на подписанный URL Blob-хранилища; Authorization на чужой
хост не уходит, поэтому редирект разбирается вручную.

Использование:
    python -X utf8 kit440_artifact_inner_weight_2026-11-13.py            # прогон 6
    python -X utf8 kit440_artifact_inner_weight_2026-11-13.py <run_id>   # другой прогон

Коды: 0 - внутренний вес прочитан; 1 - число в README не сходится с прочитанным;
2 - проверка не состоялась (нет артефакта, нет токена, Range не работает).
"""
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from importlib.machinery import SourceFileLoader

GATE_NAME = "kit_release_asset_gate_2026-11-13.py"
# Разбор каталога импортируется из приёмки ассета, чтобы реализации не разъезжались;
# поиск рядом с собой, потом в рабочей E:/tmp - перенесённая копия не привязана к tmp.
HERE = os.path.dirname(os.path.abspath(__file__))


def gate_path():
    for d in (HERE, r"E:\tmp"):
        p = os.path.join(d, GATE_NAME)
        if os.path.isfile(p):
            return p
    die("приёмка ассета %s не найдена - разбирать каталог нечем" % GATE_NAME)
API = "https://api.github.com"
UA = {"User-Agent": "kit-artifact-inner-weight", "Accept": "application/vnd.github+json"}
RUN_6 = "43388763285"
README_CLAIM = 852155223   # «852 155 223 байта» из README.ru.md:442 / README.en.md:467


def die(msg):
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s" % msg)
    raise SystemExit(2)


def token():
    """Токен берётся из credential helper и НЕ печатается ни при каком раскладе."""
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        die("git credential fill отказал: %s" % p.stderr.strip()[:120])
    for line in p.stdout.splitlines():
        k, _, v = line.partition("=")
        if k.strip() == "password" and v.strip():
            return v.strip()
    die("в credential fill нет password для github.com")


def api(url, tok):
    req = urllib.request.Request(url, headers=dict(UA, Authorization="Bearer " + tok))
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:
        die("API %s не ответил: %s" % (url.split("?")[0], str(e)[:120]))


def signed_url(arc_id, tok):
    """302 с Location на подписанный URL; сам редирект не разыгрываем, чтобы
    Authorization не ушёл на чужой хост."""
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request("%s/repos/bahooo22/Strata/actions/artifacts/%d/zip" % (API, arc_id),
                                 headers=dict(UA, Authorization="Bearer " + tok))
    try:
        opener.open(req, timeout=90)
        die("артефакт %d ответил без редиректа - скачивание пошло бы целиком" % arc_id)
    except urllib.error.HTTPError as e:
        if e.code not in (301, 302, 303, 307, 308):
            die("артефакт %d: HTTP %s %s" % (arc_id, e.code, e.read()[:120].decode("utf-8", "replace")))
        loc = e.headers.get("Location")
        if not loc:
            die("артефакт %d: редирект без Location" % arc_id)
        return loc


def get_range_head(url):
    """Фабрика get_range(a, b) для подписанного URL: Range без Authorization."""
    def get_range(a, b):
        req = urllib.request.Request(url, headers={"User-Agent": UA["User-Agent"],
                                                   "Range": "bytes=%d-%d" % (a, b)})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                status, body = r.status, r.read()
        except Exception as e:
            die("диапазон %d-%d не отдан: %s" % (a, b, str(e)[:120]))
        if status not in (200, 206):
            die("диапазон %d-%d: HTTP %s" % (a, b, status))
        if len(body) != b - a + 1:
            die("запрошен диапазон %d-%d (%d байт), сервер отдал %d - Range не работает"
                % (a, b, b - a + 1, len(body)))
        return body
    return get_range


def main(argv):
    run = argv[0] if argv else RUN_6
    gate = SourceFileLoader("gate", gate_path()).load_module()
    tok = token()

    arts = api("%s/repos/bahooo22/Strata/actions/runs/%s/artifacts?per_page=100" % (API, run), tok)
    items = arts.get("artifacts", [])
    print("прогон %s: артефактов=%d" % (run, len(items)))
    if not items:
        die("у прогона %s нет артефактов - мерить нечего" % run)

    rc = 0
    for a in items:
        name, size, arc_id = a.get("name"), a.get("size_in_bytes"), a.get("id")
        expired = a.get("expired")
        print("артефакт %s: id=%d вес=%d exp=%s archive=%s"
              % (name, arc_id, size, expired, a.get("file_source")))
        if expired:
            print("  пропущен: срок жизни истёк, хранилище его не отдаст")
            continue
        url = signed_url(arc_id, tok)
        get_range = get_range_head(url)
        res, err = gate.entries_from_bytes(get_range, size)
        if err:
            print("  НЕ РАЗОБРАН: %s" % err)
            rc = max(rc, 1)
            continue
        print("  объявлено записей=%d разобрано=%d центральный каталог=%d байт"
              % (res["declared"], res["parsed"], res["cd_bytes"]))
        for n in res["names"]:
            print("    %s = %d байт" % (n, res["sizes"].get(n, 0)))
        inner = {n: s for n, s in res["sizes"].items() if re.match(r"gpu-infer-kit-.*\.zip$", n)}
        if not inner:
            print("  внутри нет архива комплекта - значит вес 852 155 223 неоткуда брать"
                  " в этом прогоне")
            rc = max(rc, 1)
            continue
        for n, s in inner.items():
            verdict = "сходится" if s == README_CLAIM else "НЕ сходится с README (%d)" % README_CLAIM
            print("  внутренний %s = %d байт -> %s" % (n, s, verdict))
            if s != README_CLAIM:
                rc = max(rc, 1)
    print("ИТОГ: rc=%d" % rc)
    return rc


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
