#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""kit488: приёмка пуша README-пары (a820bcba) байтовым равенством живой копии.

Прежняя мера (kit484) сверяла наличие одной hand-made фразы - это подтверждает факт
правки, но не то, что на GitHub лежит ровно принятое дерево. Здесь три независимых
среза по первичнику:
1) sha256(blob коммита) против sha256(живого raw по тому же path) - побайтово;
2) каждая добавленная коммитом строка читается в живой копии, и живой файл отличается
   от предыдущей ревизии (иначе сверка пустая: файл бы не менялся);
3) ни один прогон ни одного workflow из дерева не начат после времени коммита -
   компиляция запускается только по требованию.

Коды: 0 - принято, 1 - находки, 2 - проверка не состоялась.
"""
import hashlib
import json
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

REPO = "bahooo22/Strata"
GIT_REPO = r"C:\Projects\Strata-3060Ti\engine"
UA = {"User-Agent": "kit488-push-acceptance-bytes"}
REF = sys.argv[1] if len(sys.argv) > 1 else "a820bcba"
PREV = sys.argv[2] if len(sys.argv) > 2 else "f89f40d5"
PATHS = ["packaging/kit/README.ru.md", "packaging/kit/README.en.md"]
MIN_LINE = 40


def die(msg):
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s" % msg)
    raise SystemExit(2)


def bad(msg):
    print("НАХОДКА: %s" % msg)
    return 1


def http(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:200].decode("utf-8", "replace").encode()
    except Exception as e:
        die("сбой запроса %s: %s" % (url.split("?")[0], e))


def git(*args):
    p = subprocess.run(["git", "-C", GIT_REPO] + list(args),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        die("git %s отказал: %s" % (" ".join(args), p.stderr.strip()[:200]))
    return p.stdout


def git_bytes(*args):
    p = subprocess.run(["git", "-C", GIT_REPO] + list(args), capture_output=True)
    if p.returncode != 0:
        die("git %s отказал: %s" % (" ".join(args), p.stderr.decode("utf-8", "replace").strip()[:200]))
    return p.stdout


def added_lines():
    """Добавленные коммитом строки по пути: из diff, а не из памяти."""
    out = git("diff", "--unified=0", PREV, REF, "--", *PATHS)
    per = {p: [] for p in PATHS}
    cur = None
    for line in out.splitlines():
        if line.startswith("+++ b/"):
            cur = line[6:]
            continue
        if cur is None or not line.startswith("+") or line.startswith("+++"):
            continue
        text = line[1:]
        if len(text.strip()) >= MIN_LINE:
            per.setdefault(cur, []).append(text)
    return per


def main():
    findings = 0
    tip = git("rev-parse", REF).strip()
    origin = git("rev-parse", "origin/main").strip()
    push_utc = git("log", "-1", "--format=%cI", REF).strip()
    push_dt = datetime.fromisoformat(push_utc).astimezone(timezone.utc)
    print("приёмка: ref=%s (%s) против prev=%s, origin/main=%s, время коммита=%s"
          % (REF[:8], tip[:8], PREV[:8], origin[:8], push_utc))
    if origin != tip:
        findings += bad("origin/main=%s не равна принятому %s - пуш не дошёл"
                        % (origin[:8], tip[:8]))

    per = added_lines()
    for path in PATHS:
        blob_new = git_bytes("cat-file", "blob", "%s:%s" % (tip, path))
        blob_old = git_bytes("cat-file", "blob", "%s:%s" % (PREV, path))
        st, live = http("https://raw.githubusercontent.com/%s/%s/%s" % (REPO, tip, path))
        if st != 200:
            die("raw %s отдал HTTP %s - живую копию не прочитать" % (path, st))
        h_live = hashlib.sha256(live).hexdigest()
        h_new = hashlib.sha256(blob_new).hexdigest()
        h_old = hashlib.sha256(blob_old).hexdigest()
        same_as_old = h_new == h_old
        text = live.decode("utf-8", "replace")
        adds = per.get(path, [])
        miss = [a for a in adds if a not in text]
        print("  %s: blob_коммита=%d байт sha=%s | живая=%d байт sha=%s | равны=%s | "
              "отличается от prev=%s | добавленных строк=%d не читается=%d"
              % (path, len(blob_new), h_new[:12], len(live), h_live[:12],
                 "да" if h_live == h_new else "НЕТ",
                 "нет" if same_as_old else "да", len(adds), len(miss)))
        if h_live != h_new:
            findings += bad("живая копия %s не равна blob коммита (raw=%s blob=%s) - "
                            "на GitHub лежит другое содержимое" % (path, h_live[:12], h_new[:12]))
        if same_as_old:
            findings += bad("%s: blob %s побайтово равен blob %s - правки этого коммита "
                            "в файле нет, приёмка пуста" % (path, REF[:8], PREV[:8]))
        if miss:
            findings += bad("%s: %d добавленных строк не читаются в живой копии: %r"
                            % (path, len(miss), miss[0][:70]))

    files = [f for f in git("ls-tree", "--name-only", "%s:.github/workflows" % tip).splitlines() if f]
    print("  workflow-файлов в дереве: %d - %s" % (len(files), ", ".join(files)))
    if not files:
        die("в дереве %s нет ни одного workflow-файла - список прогонов мерить не по чему" % tip[:8])
    for wf in files:
        st, raw = http("https://api.github.com/repos/%s/actions/workflows/%s/runs?per_page=5" % (REPO, wf))
        if st != 200:
            die("список прогонов %s: HTTP %s" % (wf, st))
        runs = json.loads(raw.decode("utf-8")).get("workflow_runs") or []
        fresh = [r for r in runs
                 if datetime.fromisoformat(str(r["created_at"]).replace("Z", "+00:00")) > push_dt]
        line = "; ".join("run_id=%s event=%s conclusion=%s created=%s"
                         % (r.get("id"), r.get("event"), r.get("conclusion"), r.get("created_at"))
                         for r in runs[:2]) or "прогонов нет"
        print("  %s: в списке=%d после пуша=%d | %s" % (wf, len(runs), len(fresh), line))
        if fresh:
            findings += bad("%s: после пуша начат %d прогон(ов) - компиляция только по требованию"
                            % (wf, len(fresh)))

    print("ИТОГ: находок=%d путей=%d" % (findings, len(PATHS)))
    if findings:
        raise SystemExit(1)
    print("ВЕРДИКТ: живые копии побайтово равны дереву %s, новых прогонов после пуша нет" % tip[:8])


if __name__ == "__main__":
    main()
