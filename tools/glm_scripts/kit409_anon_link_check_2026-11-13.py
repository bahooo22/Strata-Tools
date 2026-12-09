"""Доступна ли ссылка на комплект постороннему: проверка без токена, анонимными запросами.

Вопрос пользователя - «когда можно дать ссылку». Ссылка готова не тогда, когда прогон зелёный, а
когда посторонний человек без авторизации скачивает архив по прямому URL. Поэтому здесь намеренно
НЕ передаётся Authorization: любой токен спрятал бы проблему прав видимости релиза.

Три поверхности, каждая со своим кодом возврата:
  1. анонимный GET к API релиза - 200 доказывает что релиз и ассет публично видны;
  2. HEAD к прямой ссылке download/...zip - идём за редиректом на CDN, читаем Content-Length:
     без этого шага «ссылка есть» остаётся предположением о том, как GitHub отдаёт ассеты;
  3. отрывок первых 16 КБ по той же ссылке - сигнатура PK, то есть по ссылке лежит настоящий zip,
     а не страница-заглушка с кодом 200.

Код выхода: 0 - все три поверхности подтверждены; 1 - хотя бы одна не подтверждена (ссылку давать
нельзя); 2 - запрос не состоялся (сеть/redirect не читаются), то есть проверка не состоялась.
"""
import json
import sys
import urllib.error
import urllib.request

API_REL = "https://api.github.com/repos/bahooo22/Strata/releases/tags/kit-2026-11-13"
ZIP_URL = ("https://github.com/bahooo22/Strata/releases/download/"
           "kit-2026-11-13/gpu-infer-kit-2026-11-13.zip")
UA = {"User-Agent": "anon-link-check", "Accept": "application/vnd.github+json"}
# Известный размер ассета из снимка до прогона 12: сверяем, что отдаётся именно тот архив.
EXPECTED_SIZE = 852112426


class Follower(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        print("редирект %s -> %s" % (code, newurl.split("?")[0]))
        return super().redirect_request(req, fp, code, msg, headers, newurl)


OPENER = urllib.request.build_opener(Follower())


def open_anon(url, method=None, limit=None):
    req = urllib.request.Request(url, headers=UA, method=method or "GET")
    resp = OPENER.open(req, timeout=180)
    data = resp.read(limit) if limit else resp.read()
    return resp.status, dict(resp.headers), data


def main():
    rc = 0
    print("=== 1. анонимный API-взгляд на релиз (без токена) ===")
    try:
        st, _, body = open_anon(API_REL)
        j = json.loads(body or b"{}")
    except Exception as e:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %r" % (e,))
        return 2
    assets = j.get("assets") or []
    print("status=%s tag=%s name=%s draft=%s prerelease=%s ассетов=%d"
          % (st, j.get("tag_name"), j.get("name"), j.get("draft"), j.get("prerelease"), len(assets)))
    if st != 200:
        print("НАХОДКА: посторонний не видит релиз (status=%s) - ссылку давать нельзя" % st)
        return 1
    for a in assets:
        print("  ассет id=%s name=%s state=%s size=%s type=%s скачиваний=%s"
              % (a.get("id"), a.get("name"), a.get("state"), a.get("size"),
                 a.get("content_type"), a.get("download_count")))
        if str(a.get("name") or "").endswith(".zip") and a.get("state") != "uploaded":
            print("НАХОДКА: ассет %s в состоянии %s - загрузка не завершена" % (a.get("name"), a.get("state")))
            rc = 1
    if not any(str(a.get("name") or "").endswith(".zip") for a in assets):
        print("НАХОДКА: в релизе нет zip-ассета")
        rc = 1

    print("\n=== 2. HEAD к прямой ссылке на архив ===")
    try:
        st, hdr, _ = open_anon(ZIP_URL, method="HEAD")
    except Exception as e:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %r" % (e,))
        return 2
    length = hdr.get("Content-Length")
    print("status=%s Content-Length=%s Content-Type=%s"
          % (st, length, hdr.get("Content-Type")))
    if st != 200:
        print("НАХОДКА: прямая ссылка отвечает %s, а не 200" % st)
        rc = 1
    elif length is None:
        print("НАХОДКА: у ответа нет Content-Length - размер нельзя подтвердить")
        rc = 1
    else:
        got = int(length)
        print("размер по ссылке: %d байт, ожидался снимок до прогона 12: %d байт, разница %+d"
              % (got, EXPECTED_SIZE, got - EXPECTED_SIZE))
        if got < 500_000_000:
            print("НАХОДКА: по ссылке меньше 500 МБ - это не полный комплект")
            rc = 1

    print("\n=== 3. первые 16 КБ по той же ссылке: сигнатура zip ===")
    try:
        st, hdr, chunk = open_anon(ZIP_URL, limit=16384)
    except Exception as e:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %r" % (e,))
        return 2
    print("status=%s прочитано байт=%s" % (st, len(chunk)))
    head4 = chunk[:4]
    print("первые 4 байта: %s (PK\\x03\\x04 ожидается)" % head4.hex())
    if head4[:2] != b"PK":
        print("НАХОДКА: по ссылке нет заголовка PK - отдаётся не zip")
        rc = 1
    elif b"<html" in chunk[:2000].lower() or b"<!doctype" in chunk[:2000].lower():
        print("НАХОДКА: по ссылке отдаётся HTML-страница вместо архива")
        rc = 1
    else:
        print("сигнатура zip на месте")

    print("\nВЕРДИКТ: %s" % ("ССЫЛКА ГОТОВА - аноним видит релиз и скачивает настоящий zip"
                             if rc == 0 else "ССЫЛКУ ДАВАТЬ НЕЛЬЗЯ - есть находки выше"))
    return rc


if __name__ == "__main__":
    sys.exit(main())
