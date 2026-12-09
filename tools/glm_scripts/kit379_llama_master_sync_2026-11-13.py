#!/usr/bin/env python3
"""Одна редакция автоматики комплекта в форке llama.cpp: master <- kit-all-sync.

Первичник мерки kit378 (13.11): в kit-all-sync файл 11 226 байт с гейтом «набор артефакта
собран полностью» и единым списком ARTIFACT_FILES; в master - 7 682 байта со старым
списком paths в upload-artifact, то есть ровно тот состав, из-за которого красный прогон
43345549955 утащил 4 бинарника вместо 9. Релизный workflow Страты чекаутит llama по
LLAMA_REF=kit-all-sync, поэтому комплект собирается правильной редакцией, а в master
лежит устаревшая копия с тем же именем.

Чем плох второй экземпляр: список workflow в интерфейсе Actions строится по дефолтной
ветке (master), и «запуск по требованию» пользователь видит именно его. Нажатие на
Run workflow в master дало бы сборку прежним, неполным списком артефакта.

Правка обратима: исходное содержимое master отдаётся по его blob sha (печатается здесь),
а история ветки не переписывается - это обычный коммит поверх.

Использование:
    python -X utf8 kit379_llama_master_sync_2026-11-13.py           # dry-run
    python -X utf8 kit379_llama_master_sync_2026-11-13.py --apply   # коммит

Коды: 0 - dry-run сошёлся или правка применена и проверена; 1 - проверка после apply не
подтвердила идентичность; 2 - проверка не состоялась (нет токена, HTTP != 2xx).
"""
import base64
import difflib
import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/llama.cpp"
PATH = ".github/workflows/kit-build-cuda.yml"
SRC_REF = "kit-all-sync"
DST_REF = "master"
APPLY = "--apply" in sys.argv

MSG = """RU: CI: master получает ту же редакцию kit-build-cuda, что собирает комплект

Ветка сборки portable-комплекта - kit-all-sync: релизный workflow Страты чекаутит llama.cpp
по LLAMA_REF=kit-all-sync. В master лежала прежняя копия файла на 7 682 байта - без гейта
«набор артефакта собран полностью» и без единого списка ARTIFACT_FILES, то есть со списком
paths в upload-artifact, из-за которого прогон 43345549955 утащил 4 бинарника вместо 9.
Список workflow в интерфейсе Actions строится по дефолтной ветке, поэтому «запуск по
требованию» из master давал бы сборку неполным составом.

Что изменено?
- .github/workflows/kit-build-cuda.yml: содержимое заменено на редакцию из kit-all-sync
  (11 226 байт, 198 строк): единый ARTIFACT_FILES, шаг-гейт наличия каждого файла,
  upload-artifact по одному списку.

Зачем?
Две разошедшиеся копии одного workflow - дефект, который не виден ни в одном зелёном
прогоне: собирается правильная ветка, а пользователь в интерфейсе видит устаревшую.

Замеры?
kit378_llama_branch_parity_2026-11-13.py (13.11, rc=0): master 7 682 байта / kit-all-sync
11 226 байта, 84 строки unified diff, в master нет ни ARTIFACT_FILES, ни шага-гейта.

Итог
Автоматика комплекта существует в одной редакции; запуск по требованию из любой ветки
собирает один и тот же набор артефакта.

---

EN: CI: master gets the same kit-build-cuda revision that builds the kit

The kit build branch is kit-all-sync: Strata's release workflow checks llama.cpp out at
LLAMA_REF=kit-all-sync. master carried the previous copy of the file (7,682 bytes) without
the "artifact set is complete" gate and without the single ARTIFACT_FILES list - i.e. with
the inline upload-artifact path list that made run 43345549955 ship 4 binaries instead of 9.
The Actions UI lists workflows from the default branch, so "run on demand" from master would
build an incomplete artifact set.

What changed?
- .github/workflows/kit-build-cuda.yml: replaced with the kit-all-sync revision (11,226 bytes,
  198 lines): one ARTIFACT_FILES list, a per-file presence gate, upload-artifact driven by
  that same list.

Why?
Two diverging copies of one workflow is a defect no green run can show: the right branch
builds, while the user sees the stale one in the UI.

Verified
kit378_llama_branch_parity (13.11, rc=0): master 7,682 B vs kit-all-sync 11,226 B, 84 diff
lines; master has neither ARTIFACT_FILES nor the gate step.

Result
The kit automation exists in a single revision; running on demand from any branch produces
the same artifact set.
"""


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, timeout=30)
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip()
    return None


def call(method, url, tok, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    h = {"User-Agent": "llama-master-sync", "Accept": "application/vnd.github+json",
         "Authorization": "Bearer " + tok}
    if data:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:400].decode("utf-8", "replace")


def fetch_file(tok, ref):
    st, meta = call("GET", "%s/repos/%s/contents/%s?ref=%s" % (API, REPO, PATH, ref), tok)
    if st != 200:
        sys.exit("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s@%s HTTP %s: %s" % (PATH, ref, st, str(meta)[:200]))
    txt = base64.b64decode(meta["content"]).decode("utf-8")
    print("%-13s sha=%s байт=%d строк=%d" % (ref, meta["sha"], len(txt.encode()), txt.count("\n") + 1))
    return txt, meta["sha"], meta.get("commit_id") or ""


def main():
    tok = token()
    if not tok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: токен не получен")
        return 2
    src, src_sha, src_commit = fetch_file(tok, SRC_REF)
    dst, dst_sha, dst_commit = fetch_file(tok, DST_REF)
    if src == dst:
        print("ИТОГ: редакции уже идентичны - правка не нужна")
        return 0
    d = list(difflib.unified_diff(dst.splitlines(), src.splitlines(),
                                  "master", SRC_REF, lineterm="", n=0))
    print("\ndiff master -> %s: %d строк, %d добавлено, %d удалено"
          % (SRC_REF, len(d), sum(1 for x in d if x.startswith("+") and not x.startswith("+++")),
             sum(1 for x in d if x.startswith("-") and not x.startswith("---"))))
    print("ключевые признаки новой редакции в master сейчас:")
    for key in ("ARTIFACT_FILES", "Гейт «набор артефакта собран полностью»", "workflow_dispatch"):
        print("   %-46s master=%s  %s=%s" % (key, key in dst, SRC_REF, key in src))
    print("\nоткат: PUT с содержимым blob sha %s (коммит %s)" % (dst_sha, dst_commit))
    if not APPLY:
        print("РЕЖИМ ПРОСМОТРА: коммит не отправлен (добавь --apply)")
        return 0
    st, res = call("PUT", "%s/repos/%s/contents/%s" % (API, REPO, PATH), tok, {
        "message": MSG, "content": base64.b64encode(src.encode()).decode(), "sha": dst_sha,
        "branch": DST_REF})
    if st not in (200, 201):
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: PUT HTTP %s: %s" % (st, str(res)[:300]))
        return 2
    ch = res.get("commit") or {}
    print("PUT ok: коммит=%s" % (ch.get("sha") or "")[:10])
    after, _, _ = fetch_file(tok, DST_REF)
    same = after == src
    print("ИТОГ: master идентичен %s = %s (байт %d -> %d)"
          % (SRC_REF, same, len(dst.encode()), len(after.encode())))
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
