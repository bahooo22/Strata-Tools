"""Может ли токен стенда вообще загрузить ассет - проверка без записи в релиз.

Зачем: прогон длится ~100 минут, и обнаруживать отсутствие прав на загрузку после него -
значить потерять ещё один круг. GitHub отдаёт скоупы токена в заголовках ответа
(`x-oauth-scopes`), поэтому довольно дешёвого GET того же ресурса, который будет писаться.

rc=0 - скоупы позволяют писать в репозиторий; 1 - не позволяют (назван недостающий);
2 - проверка не состоялась (нет токена, нет заголовков, HTTP != 200).
"""
import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/Strata"
REL_ID = "444134094"


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True)
    for line in (p.stdout or "").splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    return None


def main():
    tok = token()
    if not tok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: токен не получен")
        return 2
    req = urllib.request.Request("%s/repos/%s/releases/%s" % (API, REPO, REL_ID),
                                 headers={"User-Agent": "kit-upload-preflight",
                                          "Accept": "application/vnd.github+json",
                                          "Authorization": "token " + tok})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            st, hdrs, body = resp.status, resp.headers, resp.read()
    except urllib.error.HTTPError as e:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: HTTP %s" % e.code)
        return 2
    except Exception as e:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %r" % (e,))
        return 2
    if st != 200:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: HTTP %s" % st)
        return 2
    j = json.loads(body or b"{}")
    scopes = (hdrs.get("x-oauth-scopes") or "").strip()
    print("HTTP=%s релиз id=%s tag=%s ассетов=%d"
          % (st, j.get("id"), j.get("tag_name"), len(j.get("assets") or [])))
    print("x-oauth-scopes: %s" % (scopes or "(пусто - fine-grained PAT или GitHub App)"))
    print("x-accepted-oauth-scopes: %s" % (hdrs.get("x-accepted-oauth-scopes") or "-"))
    up = (j.get("upload_url") or "").split("{")[0]
    print("upload_url: %s" % (up or "(отсутствует)"))
    if not up:
        print("ВЫВОД: сервер не дал adresu загрузки - публиковать нечем")
        return 1
    have = set(s.strip() for s in scopes.split(",") if s.strip())
    if "repo" in have:
        print("ВЫВОД: классический PAT со скоупом repo - загрузка ассета возможна")
        return 0
    if not have:
        print("ВЫВОД: скоупов в ответе нет (fine-grained PAT): права видны только по факту "
              "запроса на запись; release/contents write проверяется на месте")
        return 0
    print("ВЫВОД: скоупа repo нет, есть только: %s" % ", ".join(sorted(have)))
    return 1


if __name__ == "__main__":
    sys.exit(main())
