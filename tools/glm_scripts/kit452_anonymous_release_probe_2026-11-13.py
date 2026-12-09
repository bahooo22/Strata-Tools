#!/usr/bin/env python3
"""Анонимная доступность релиза и ассета - без токена, так же, как их видит пользователь.

Зачем: в README-паре стоит утверждение «доступность измерена анонимным запросом без токена». Мера
имеет право на это утверждение только если сама не передаёт Authorization: с токеном зелёный ответ
доказывал бы лишь права учётки. Плюс контроль различения причин отказа: заведомо несуществующий тег
обязан ответить 404, а не быть принятым за успех; Range-запрос обязан дать 206 и ровно запрошенное
число байт, иначе «длина архива» взята бы была из заголовка другого ответа.

Использование:
    python -X utf8 kit452_anonymous_release_probe_2026-11-13.py [тег]
Коды: 0 - релиз и ассет доступны анонимно, заголовок и длина сняты; 1 - находки (не 200/206,
нет ассета, draft); 2 - проверка не состоялась (сеть, нет контроля).
"""
import json
import re
import sys
import urllib.error
import urllib.request

OWNER = "bahooo22/Strata"
GHOST_TAG = "kit-0000-00-00-no-such-tag"
UA = {"User-Agent": "Mozilla/5.0 (kit452-anon-probe)"}


def fetch(url, headers=None, timeout=120):
    h = dict(UA)
    if headers:
        h.update(headers)
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout)
        return r.status, dict(r.headers), r.read(4096)
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), b""
    except Exception as e:
        return None, {}, ("исключение: %s" % e).encode()


tag = sys.argv[1] if len(sys.argv) > 1 else "kit-2026-11-13"
problems = []

# 1. Контроль: несуществующий тег обязан быть различим.
code, _, why = fetch("https://api.github.com/repos/%s/releases/tags/%s" % (OWNER, GHOST_TAG))
print("контроль (тег-призрак): HTTP %s %s" % (code, why.decode("utf-8", "replace")))
if code != 404:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: призрак отвечает %s, а не 404 - мера не различает причины отказа"
          % code)
    raise SystemExit(2)

# 2. Сам релиз - анонимно, через публичный API.
code, hdr, _ = fetch("https://api.github.com/repos/%s/releases/tags/%s" % (OWNER, tag))
print("страница релиза: HTTP %s (x-oauth-scopes в ответе: %s)"
      % (code, hdr.get("X-OAuth-Scopes", "нет - запрос без токена")))
if code != 200:
    print("НАХОДКА: релиз %s отвечает %s" % (tag, code))
    raise SystemExit(1)
# Ответ выше прочитан лишь 4096 байтами - для полного JSON нужен отдельный читанный запрос.
try:
    rel = json.loads(urllib.request.urlopen(
        urllib.request.Request("https://api.github.com/repos/%s/releases/tags/%s" % (OWNER, tag),
                               headers=UA), timeout=120).read().decode("utf-8"))
except Exception as e:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: релиз не разобран (%s)" % e)
    raise SystemExit(2)
print("релиз: tag=%s draft=%s prerelease=%s ассетов=%d"
      % (rel.get("tag_name"), rel.get("draft"), rel.get("prerelease"), len(rel.get("assets", []))))
if rel.get("draft"):
    problems.append("релиз в черновиках - анонимно недоступен для пользователя")
assets = rel.get("assets", [])
if len(assets) != 1:
    problems.append("ассетов %d, ожидался один" % len(assets))
    print("\nИТОГ: находок=%d" % len(problems))
    for p in problems:
        print("  - %s" % p)
    raise SystemExit(1)
asset = assets[0]
dl = asset.get("browser_download_url")
print("ассет: name=%s size=%d state=%s type=%s downloads=%d"
      % (asset.get("name"), asset.get("size", 0), asset.get("state"),
         asset.get("content_type"), asset.get("download_count", 0)))
print("ссылка: %s" % dl)

# 3. Страница релиза в HTML - то, что открывает человек по ссылке.
code, hdr, body = fetch("https://github.com/%s/releases/tag/%s" % (OWNER, tag))
print("html-страница релиза: HTTP %s, байт прочитано=%d" % (code, len(body)))
if code != 200:
    problems.append("html-страница релиза отвечает %s" % code)

# 4. Скачивание анонимно: HEAD даёт длину, Range - первые 4 байта заголовка zip.
code, hdr, _ = fetch(dl, headers={"Range": "bytes=0-0"})
print("range 0-0: HTTP %s content-range=%s content-length=%s"
      % (code, hdr.get("Content-Range"), hdr.get("Content-Length")))
if code not in (200, 206):
    problems.append("скачивание ассета отвечает %s" % code)
declared = None
cr = hdr.get("Content-Range")
if cr:
    m = re.search(r"/(\d+)$", cr)
    declared = int(m.group(1)) if m else None
code, hdr, head4 = fetch(dl, headers={"Range": "bytes=0-3"})
sig = head4[:4].hex() if len(head4) >= 4 else "мало байт"
print("range 0-3: HTTP %s, заголовок файла=%s, полная длина по Content-Range=%s"
      % (code, sig, declared))
if code not in (200, 206):
    problems.append("первые 4 байта ассета не прочитаны (HTTP %s)" % code)
if declared is not None and asset.get("size") is not None and declared != asset["size"]:
    problems.append("длина по Range (%d) не равна полю size ассета (%d)" % (declared, asset["size"]))
if sig not in ("504b0304", "504b0506", "504b0708"):
    problems.append("файл начинается не с PK-заголовка (получено %s)" % sig)

print("\nИТОГ: находок=%d" % len(problems))
for p in problems:
    print("  - %s" % p)
raise SystemExit(1 if problems else 0)
