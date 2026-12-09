"""Один и тот же файл сборки на двух ветках форка llama.cpp: проверка утверждения README.

Зачем: README комплекта (строки 187-188) утверждает, что обе ветки на GitHub отдают один и тот же
blob `07f54bd27` - 11 226 байт, 198 строк. Утверждение про сервер нельзя проверять локальным
деревом: локальный `master` отставал и показывал прежнюю редакцию в 7 616 байт. Поэтому здесь
читается содержимое файла по двум ref одним и тем же запросом, и сравниваются sha, размер и
число строк.

Коды выхода: 0 - ref читались оба и содержимое совпадает (утверждение README в силе);
1 - ref читались оба, но содержимое разное (утверждение ложно, надо править README или ветку);
2 - хотя бы один ref не прочитан или блок не разобран (проверка не состоялась - вывод не значим).
"""
import base64
import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/llama.cpp"
PATH = ".github/workflows/kit-build-cuda.yml"
REFS = ("master", "kit-all-sync")
CLAIM = {"sha": "07f54bd27", "bytes": 11226, "lines": 198}


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    for line in (p.stdout or "").splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    return None


def get(tok, url):
    req = urllib.request.Request(url, headers={
        "User-Agent": "kit-branch-parity", "Accept": "application/vnd.github+json",
        "Authorization": "token " + tok})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, {"_error": e.read().decode("utf-8", "replace")[:200]}
    except Exception as e:
        return None, {"_error": repr(e)}


def file_at(tok, ref):
    """Возвращает (sha, байты, строки) или (None, причина)."""
    st, j = get(tok, "%s/repos/%s/contents/%s?ref=%s" % (API, REPO, PATH, ref))
    if st != 200 or "content" not in j:
        return None, "status=%s %s" % (st, (j.get("_error") or "")[:120])
    raw = base64.b64decode(j["content"])
    return j["sha"], (len(raw), raw.decode("utf-8", "replace").count("\n") + 1)


def main():
    tok = token()
    if not tok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: токен не получен")
        return 2
    seen = {}
    for ref in REFS:
        sha, info = file_at(tok, ref)
        if sha is None:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s@%s не читается (%s)" % (REPO, ref, info))
            return 2
        size, lines = info
        seen[ref] = (sha, size, lines)
        print("%-14s sha=%s байт=%d строк=%d" % (ref, sha[:12], size, lines))

    same = seen[REFS[0]] == seen[REFS[1]]
    print("совпадение двух ref: %s" % ("да" if same else "нет"))
    print("заявка README: sha=%s байт=%d строк=%d" % (CLAIM["sha"], CLAIM["bytes"], CLAIM["lines"]))
    claim_ok = all(seen[r][0].startswith(CLAIM["sha"]) and seen[r][1] == CLAIM["bytes"]
                   and seen[r][2] == CLAIM["lines"] for r in REFS)
    print("заявка подтверждена по обоим ref: %s" % ("да" if claim_ok else "нет"))
    if not same:
        print("ИТОГ: ветки отдают РАЗНОЕ содержимое - утверждение README ложно")
        return 1
    if not claim_ok:
        print("ИТОГ: ветки совпали, но числа README устарели - править README")
        return 1
    print("ИТОГ: оба ref отдают один blob, числа README подтверждены")
    return 0


if __name__ == "__main__":
    sys.exit(main())
