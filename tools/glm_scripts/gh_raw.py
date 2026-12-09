"""Одноразовый первичник: тянет API-путь или raw-файл github.com и печатает ответ.

Нужен потому, что GitHub MCP не отдаёт ни чтение, ни запись (-32602), а `gh` на хосте нет:
     python -X utf8 gh_raw.py repos/actions/upload-artifact/contents/src
     python -X utf8 gh_raw.py --raw actions/upload-artifact v4 src/search.ts
     python -X utf8 gh_raw.py --raw bahooo22/Strata main .github/workflows/kit-build.yml

Путь API пишется БЕЗ ведущего слэша: Git Bash подставляет к ведущему слэшу свой префикс
(/Program Files/Git/...), и URL перестаёт быть валидным. Каталог API печатается списком имён,
raw - текстом с номерами строк. Токен берётся из git credential fill и никогда не печатается;
публичные репы читаются и без него.
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys
import urllib.request

API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    return ""


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "strata-kit-ci/1.0",
                                               "Accept": "application/vnd.github+json"})
    tok = token()
    if tok:
        req.add_header("Authorization", "token " + tok)
    with urllib.request.urlopen(req, timeout=90) as resp:
        return resp.read()


def main() -> int:
    a = sys.argv[1:]
    if not a:
        print("ОТКАЗ: нужен путь API или --raw РЕП ССЫЛКА ФАЙЛ")
        return 2
    if a[0] == "--raw":
        if len(a) != 4:
            print("ОТКАЗ: --raw ждёт реп, ссылку и файл")
            return 2
        text = fetch("%s/%s/%s/%s" % (RAW, a[1], a[2], a[3])).decode("utf-8", "replace")
        for n, line in enumerate(text.splitlines(), 1):
            print("%5d\t%s" % (n, line))
        return 0
    path = a[0].lstrip("/")
    body = json.loads(fetch(API + "/" + path) or b"{}")
    if isinstance(body, list):
        for e in body:
            print("%-8s %s" % (e.get("type", ""), e.get("name", "")))
        return 0
    if body.get("encoding") == "base64" and "content" in body:
        print(base64.b64decode(body["content"]).decode("utf-8", "replace"))
    else:
        print(json.dumps(body, ensure_ascii=False, indent=1)[:4000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
