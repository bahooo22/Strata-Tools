#!/usr/bin/env python3
"""Полная мерка триггеров компиляции: ВСЕ workflow-файлы в живых ветках обоих форков.

Зачем: правка одного файла не доказывает выполнение требования «компиляция только по
требованию, а не при каждом пуше» - в ветке может лежать второй workflow с push, а
прогон собирается по триггерам ЦЕЛЕВОЙ ветки. Здесь по каждому файлу печатается
признак push и блок on, поэтому вывод закрывает область, а не одну находку.

Коды: 0 - ни в одном файле живой ветки нет push-триггера; 1 - находки есть;
2 - проверка не состоялась (нет токена, нет сети, пустой список файлов).
"""
import base64
import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
UA = {"User-Agent": "trigger-audit", "Accept": "application/vnd.github+json"}
# (репозиторий, ветки, в которых живёт сборка)
TARGETS = [
    ("bahooo22/Strata", ["main"]),
    ("bahooo22/llama.cpp", ["master", "kit-all-sync"]),
]


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, timeout=30)
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip()
    return None


def get(url, tok):
    req = urllib.request.Request(url, headers=dict(UA, Authorization="Bearer " + tok))
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def main():
    tok = token()
    if not tok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: токен не получен")
        return 2
    findings = []
    total_files = 0
    for repo, branches in TARGETS:
        for br in branches:
            st, body = get("%s/repos/%s/contents/.github/workflows?ref=%s" % (API, repo, br), tok)
            if st == 404:
                print("%s @ %-13s каталога workflows нет (404)" % (repo, br))
                continue
            if st != 200:
                print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s @ %s HTTP %s" % (repo, br, st))
                return 2
            entries = json.loads(body)
            names = [e["name"] for e in entries if e["name"].endswith((".yml", ".yaml"))]
            if not names:
                print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s @ %s - ни одного yml" % (repo, br))
                return 2
            for name in sorted(names):
                st2, b2 = get("%s/repos/%s/contents/.github/workflows/%s?ref=%s"
                              % (API, repo, name, br), tok)
                if st2 != 200:
                    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s @ %s/%s HTTP %s" % (repo, br, name, st2))
                    return 2
                meta = json.loads(b2)
                txt = base64.b64decode(meta["content"]).decode("utf-8", "replace")
                total_files += 1
                lines = txt.splitlines()
                try:
                    on_at = next(i for i, l in enumerate(lines) if l.rstrip() in ("on:", "on: |"))
                except StopIteration:
                    on_at = None
                block = []
                if on_at is not None:
                    for l in lines[on_at + 1:]:
                        if l and not l.startswith((" ", "\t", "#")):
                            break
                        if l.strip().startswith("#"):
                            continue
                        block.append(l.rstrip())
                # push-триггер = ключ push внутри блока on, а не слово где угодно
                has_push = any(l.strip().rstrip(":") == "push" for l in block)
                trig = [l.strip().rstrip(":") for l in block
                        if l.startswith("  ") and not l.startswith("    ") and l.strip()]
                print("%s @ %-13s %-24s байт=%-6d push=%-5s триггеры: %s"
                      % (repo, br, name, len(txt.encode()), has_push, ", ".join(trig) or "?"))
                if has_push:
                    findings.append("%s@%s/%s" % (repo, br, name))
    print("ИТОГ: файлов проверено=%d с push-триггером=%d%s"
          % (total_files, len(findings), (" - " + "; ".join(findings)) if findings else ""))
    if total_files == 0:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: пустой вход")
        return 2
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
