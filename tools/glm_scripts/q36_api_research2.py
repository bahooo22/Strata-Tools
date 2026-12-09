#!/usr/bin/env python3
# Первичники раунд 2: MTP-замеры в апстриме Strata (#5275, #5338, #5240, #1412) + дефолтная ветка
# llama.cpp. Только GET, ничего не пишет в дерево. Вывод: E:/tmp/q36_api2.txt, rc: E:/tmp/q36_api2_rc.txt
import json
import urllib.request

OUT = r"E:\tmp\q36_api2.txt"
RC = r"E:\tmp\q36_api2_rc.txt"
UA = {"User-Agent": "qoder-research-probe", "Accept": "application/vnd.github+json"}
fail = 0
lines = []


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.status, r.read().decode("utf-8", "replace")


def issue(repo, num, body_limit, comment_limit, ncom=10):
    global fail
    try:
        st, b = get("https://api.github.com/repos/%s/issues/%d" % (repo, num))
        i = json.loads(b)
        lines.append("=== %s#%d HTTP %d" % (repo, num, st))
        lines.append("title=%s" % i["title"])
        lines.append("state=%s created=%s closed=%s comments=%d url=%s" % (
            i["state"], i["created_at"], i.get("closed_at"), i["comments"], i["html_url"]))
        lines.append("--- body (%d симв. лимит) ---" % body_limit)
        lines.append((i.get("body") or "")[:body_limit])
    except Exception as e:
        fail += 1
        lines.append("FAIL issue %s#%d: %r" % (repo, num, e))
        return
    try:
        st, b = get("https://api.github.com/repos/%s/issues/%d/comments?per_page=%d" % (repo, num, ncom))
        for c in json.loads(b):
            lines.append("--- comment %s %s (HTTP %d) ---" % (c["user"]["login"], c["created_at"], st))
            lines.append((c.get("body") or "")[:comment_limit])
    except Exception as e:
        fail += 1
        lines.append("FAIL comments %s#%d: %r" % (repo, num, e))


for num, bl, cl in ((5275, 5200, 1500), (5338, 3000, 900), (5240, 2500, 900), (1412, 2500, 900)):
    issue("Niko1221/Strata", num, bl, cl)

try:
    st, b = get("https://api.github.com/repos/ggml-org/llama.cpp")
    d = json.loads(b)
    lines.append("=== llama.cpp default_branch=%s pushed_at=%s" % (d["default_branch"], d["pushed_at"]))
    st, b = get("https://api.github.com/repos/ggml-org/llama.cpp/commits?sha=" + d["default_branch"] + "&per_page=1")
    c = json.loads(b)[0]
    lines.append("llama tip: sha=%s date=%s subject=%s" % (
        c["sha"], c["commit"]["author"]["date"], c["commit"]["message"].splitlines()[0][:100]))
except Exception as e:
    fail += 1
    lines.append("FAIL llama tip: %r" % e)

# Пин для speculative.md: последние коммиты файла на дефолтной ветке
try:
    st, b = get("https://api.github.com/repos/ggml-org/llama.cpp/commits"
                "?path=docs/speculative.md&per_page=1")
    c = json.loads(b)[0]
    lines.append("speculative.md last commit: sha=%s date=%s subject=%s" % (
        c["sha"], c["commit"]["author"]["date"], c["commit"]["message"].splitlines()[0][:100]))
except Exception as e:
    fail += 1
    lines.append("FAIL speculative.md last: %r" % e)

with open(OUT, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(lines) + "\n")
with open(RC, "w", encoding="utf-8") as f:
    f.write("rc=0 fail=%d lines=%d\n" % (fail, len(lines)))
