#!/usr/bin/env python3
"""Триггеры автоматики комплекта по первичнику сервера: компиляции не должны идти на каждый push.

Зачем: требование пользователя - компиляции запускаются по требованию, а не при каждом пуше.
Локальное дерево стенда это показывает, но доказательство обязано относиться к тому, что реально
лежит в форках: репозиторий публичный, и пуш с другим содержимым вернул бы push-прогоны. additionally
в списке прогонов llama.cpp видны два запуска с event=push (03:33Z и 04:42Z) - предредакционные, и
надо подтвердить, что после правки их больше не будет.

Файл читается contents API с явным указанием ветки (дефолтная не принимается), затем из блока `on:`
разбираются только его ключи события. Коды: 0 - во всех трёх файлах компиляция запускается только
по требованию (+ релизный по published); 1 - найден push или pull_request в compile-файле;
2 - проверка не состоялась (нет токена/файла, блок on: не разобран).
"""
import base64
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
# (репозиторий, ref, путь, что разрешено в on:)
TARGETS = [
    ("bahooo22/Strata", "main", ".github/workflows/kit-build.yml", {"workflow_dispatch"}),
    ("bahooo22/Strata", "main", ".github/workflows/kit-release.yml",
     {"release", "workflow_dispatch"}),
    ("bahooo22/llama.cpp", "kit-all-sync", ".github/workflows/kit-build-cuda.yml",
     {"workflow_dispatch"}),
]
RX_ON = re.compile(r"^on:\s*$")
RX_TOP = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*:")


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=30)
    for line in (p.stdout or "").splitlines():
        k, _, v = line.partition("=")
        if k.strip() == "password" and v.strip():
            return v.strip()
    return None


def get(tok, url):
    req = urllib.request.Request(url, headers={
        "User-Agent": "kit-triggers-on-server", "Accept": "application/vnd.github+json",
        "Authorization": "token " + tok})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def on_keys(text):
    """Ключи событий внутри блока `on:` - только верхнего уровня, без вложенных типов."""
    keys = []
    inside = False
    for line in text.splitlines():
        if RX_ON.match(line):
            inside = True
            continue
        if inside:
            if not line.strip() or line.strip().startswith("#"):
                continue
            if RX_TOP.match(line):          # следующая секция верхнего уровня - блок on: кончился
                break
            m = re.match(r"^  ([A-Za-z_][A-Za-z0-9_-]*):", line)
            if m:
                keys.append(m.group(1))
    return keys


def main():
    tok = token()
    if not tok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: токен не получен")
        return 2
    bad = []
    unread = 0
    for repo, ref, path, allowed in TARGETS:
        url = "%s/repos/%s/contents/%s?ref=%s" % (API, repo, path, ref)
        st, body = get(tok, url)
        if st != 200:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s@%s HTTP %s" % (repo, path, st))
            unread += 1
            continue
        try:
            j = json.loads(body)
            text = base64.b64decode(j.get("content", "")).decode("utf-8", "replace")
        except Exception as e:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s не разобран (%r)" % (path, e))
            unread += 1
            continue
        keys = on_keys(text)
        if not keys:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: в %s блок on: не найден (%d байт)"
                  % (path, len(text.encode("utf-8"))))
            unread += 1
            continue
        extra = [k for k in keys if k not in allowed]
        print("%s@%s %s: on=%s байт=%d sha=%s %s"
              % (repo, ref, path, ",".join(keys), len(text.encode("utf-8")),
                 str(j.get("sha"))[:8], "ОК" if not extra else "ЛИШНИЕ: " + ",".join(extra)))
        if extra:
            bad.append("%s: %s" % (path, ",".join(extra)))
    if unread:
        return 2
    if bad:
        print("ИТОГ: найдены запрещённые триггеры: %s" % "; ".join(bad))
        return 1
    print("ИТОГ: компиляции во всех трёх файлах - только по требованию, релизный плюс по published")
    return 0


if __name__ == "__main__":
    sys.exit(main())
