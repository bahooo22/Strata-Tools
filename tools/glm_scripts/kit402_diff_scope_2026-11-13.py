"""Что изменилось в движках после прогона 11: бинарники или только тексты.

Нужно перед перезапуском релизной сборки с тем же тегом: ассет будет перезаписан (gh release upload
--clobber), и честный вердикт «перезапись даёт тот же комплект» держит только сравнение ревизий.
Меряются пути коммитов между ревизией прогона 11 и текущим HEAD обеих веток. Если изменены ровно
workflow и тексты комплекта - содержимое exe/dll не меняется, меняется README внутри архива.

Коды: 2 - токен не получен или compare не отвечает (сравнение не состоялось); 1 - затронуты пути
вне разрешённых префиксов, то есть бинарники соберутся другие; 0 - изменены только разрешённые
префиксы.
"""
import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
# (репозиторий, база = ревизия прогона 11, голова = рабочая ветка сборки)
PAIRS = [
    ("bahooo22/Strata", "5db1fd6", "main"),
    ("bahooo22/llama.cpp", "b206f72", "kit-all-sync"),
]
# Префиксы, которые не попадают в exe/dll: workflow и тексты комплекта.
WHITE = (".github/workflows/", "packaging/kit/README")
OUT = r"E:/tmp/kit402_diff_scope.json"


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True)
    for line in (p.stdout or "").splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    return None


def get(tok, url):
    req = urllib.request.Request(url, headers={
        "User-Agent": "kit-diff-scope", "Accept": "application/vnd.github+json",
        "Authorization": "token " + tok})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, {"_error": e.read().decode("utf-8", "replace")[:300]}
    except Exception as e:
        return None, {"_error": repr(e)}


def main():
    tok = token()
    if not tok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: токен не получен")
        return 2
    report, outside = {}, []
    for repo, base, head in PAIRS:
        st, ref = get(tok, "%s/repos/%s/commits/%s" % (API, repo, head))
        if st != 200:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s %s не читается (status=%s %s)"
                  % (repo, head, st, ref.get("_error", "")))
            return 2
        st, cmp_ = get(tok, "%s/repos/%s/compare/%s...%s" % (API, repo, base, head))
        if st != 200:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: compare %s %s...%s status=%s %s"
                  % (repo, base, head, st, cmp_.get("_error", "")))
            return 2
        files = [f.get("filename", "") for f in (cmp_.get("files") or [])]
        commits = [c["sha"][:7] for c in (cmp_.get("commits") or [])]
        report[repo] = {"head": ref["sha"][:9], "base": base, "behind": len(commits),
                        "commits": commits, "files": files,
                        "truncated": cmp_.get("status") == "diverged" or len(files) >= 300}
        print("%s: голова %s (%s), коммитов после ревизии прогона: %d"
              % (repo, ref["sha"][:9], head, len(commits)))
        for f in files:
            tag = "текст/workflow" if f.startswith(WHITE) else "ИНОЙ ПУТЬ"
            print("   [%s] %s" % (tag, f))
            if not f.startswith(WHITE):
                outside.append("%s:%s" % (repo, f))
        if not files:
            print("   изменённых файлов нет - голова совпадает с ревизией прогона")
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
    print("сводка сохранена: %s" % OUT)
    n_files = sum(len(v["files"]) for v in report.values())
    print("всего изменённых путей: %d, вне разрешённых префиксов: %d" % (n_files, len(outside)))
    if n_files == 0:
        print("ВЕРДИКТ: обе головы совпадают с ревизиями прогона 11 - архив будет байт-в-байт прежним")
        return 0
    if outside:
        for x in outside:
            print("ВНИМАНИЕ: затронут код сборки: %s" % x)
        print("ВЕРДИКТ: бинарники соберутся другими - перезапись ассета меняет содержимое комплекта")
        return 1
    print("ВЕРДИКТ: изменены только workflow и тексты комплекта - exe/dll не меняются,"
          " внутри архива обновятся README")
    return 0


if __name__ == "__main__":
    sys.exit(main())
