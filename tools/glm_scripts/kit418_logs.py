"""Скачивает zip-лог прогона Actions и печатает строки мерок по ключевым подстрокам.

    python kit418_logs.py --repo bahooo22/Strata --run 43359812438
    python kit418_logs.py --repo ... --run ... --grep 'замыкание набора'

Ключевые подстроки по умолчанию: мерки комплекта и любая находка/отказ.
"""
from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
import zipfile
import urllib.error
import urllib.request

API = "https://api.github.com"
DEFAULT_KEYS = (
    "замыкание набора", "verify_zip", "реестр зависимостей", "импортов",
    "маркер", "build_kind", "холодн", "elf", "ОТКАЗ", "::error",
    "selftest", "ok=", "bad=", "записей", " МиБ", "сек",
    # upload-artifact молча предупреждает, если пути нет в дереве: ровно тот класс,
    # из-за которого артефакт сборки llama.cpp был неполным в прогоне 43345549955
    "No files were found", "With the provided path", "total of", "artifact(s)",
    "Size of artifact",
)


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("нет пароля в git credential fill")


TOK = token()


def api_json(path: str):
    r = urllib.request.Request(API + path, headers={
        "Authorization": "token " + TOK, "Accept": "application/vnd.github+json",
        "User-Agent": "strata-kit-ci/1.0"})
    with urllib.request.urlopen(r, timeout=90) as resp:
        return json.loads(resp.read() or b"{}")


def download(run_id: int, repo: str, dest: str) -> None:
    url = "%s/repos/%s/actions/runs/%d/logs" % (API, repo, run_id)
    req = urllib.request.Request(url, headers={"User-Agent": "strata-kit-ci/1.0",
                                               "Authorization": "token " + TOK})
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            data = resp.read()
    except urllib.error.HTTPError as e:
        # 302 на Azure обычно приходит без авторизации; второй заход - без заголовка
        req2 = urllib.request.Request(url, headers={"User-Agent": "strata-kit-ci/1.0"})
        with urllib.request.urlopen(req2, timeout=300) as resp:
            data = resp.read()
        if e.code not in (200, 302):
            raise
    with open(dest, "wb") as fh:
        fh.write(data)
    print("лог скачан: %s (%d байт)" % (dest, len(data)))


def main() -> int:
    a = sys.argv
    repo = a[a.index("--repo") + 1] if "--repo" in a else "bahooo22/Strata"
    run = int(a[a.index("--run") + 1]) if "--run" in a else 0
    if not run:
        print("нужен --run <id>")
        return 2
    keys = [a[a.index("--grep") + 1]] if "--grep" in a else list(DEFAULT_KEYS)
    pat = re.compile("|".join(re.escape(k) for k in keys))
    outdir = os.path.join(r"C:\tmp", "kit418", str(run))
    os.makedirs(outdir, exist_ok=True)
    zpath = os.path.join(outdir, "logs.zip")
    try:
        download(run, repo, zpath)
    except urllib.error.HTTPError as e:
        # У ещё идущего прогона архив лога не отдаётся (403/404). Это «проверка не
        # состоялась», а не «строк мер нет»: отличать причины обязан сам зонд.
        print("ЛОГ НЕ ОТДАН st=%s run=%s repo=%s - у идущего прогона логов ещё нет; "
              "проверка не состоялась" % (e.code, run, repo))
        return 2
    with zipfile.ZipFile(zpath) as z:
        z.extractall(outdir)
        names = [n for n in z.namelist() if n.lower().endswith(".txt")]
    print("файлов логов: %d" % len(names))
    if not names:
        print("АРХИВ БЕЗ ФАЙЛОВ ЛОГА - проверка не состоялась")
        return 2
    hits = 0
    for n in sorted(names):
        p = os.path.join(outdir, n.replace("/", os.sep))
        try:
            with open(p, encoding="utf-8", errors="replace") as fh:
                lines = fh.read().splitlines()
        except OSError as e:
            print("  не читается %s: %s" % (n, e))
            continue
        job = os.path.dirname(n) or n
        for line in lines:
            if pat.search(line):
                hits += 1
                print("%s | %s" % (job[:60], line.strip()[:220]))
    print("hits=%d" % hits)
    if hits == 0:
        print("НИ ОДНОЙ СТРОКИ МЕРЫ - проверка не состоялась, а не «мерок нет»")
        return 2
    try:
        st = api_json("/repos/%s/actions/runs/%d/jobs" % (repo, run))
    except urllib.error.HTTPError as e:
        print("список job не отдан st=%s - строки меры выше сняты, status/job нет" % e.code)
        return 0
    for j in st.get("jobs", []):
        print("job %-34s %-10s %-10s %s -> %s" % (
            j["name"][:34], j.get("status"), j.get("conclusion"),
            j.get("started_at"), j.get("completed_at")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
