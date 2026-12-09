#!/usr/bin/env python3
# Первичники для research-пункта [3]: llama.cpp docs/speculative.md (SHA+дата), Strata issue #5238
# (состояние, закрытие, комментарии), Strata pinned.cu (pin ref + размер).
# Только HTTP GET к публичным API, ничего не пишет в дерево. Токен не используется.
# Вывод: E:/tmp/q36_api.txt, rc: E:/tmp/q36_api_rc.txt
import json
import urllib.request

OUT = r"E:\tmp\q36_api.txt"
RC = r"E:\tmp\q36_api_rc.txt"
UA = {"User-Agent": "qoder-research-probe", "Accept": "application/vnd.github+json"}


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.status, r.read().decode("utf-8", "replace")


lines = []
fail = 0


def note(s):
    lines.append(s)


try:
    st, body = get("https://api.github.com/repos/ggml-org/llama.cpp/commits"
                   "?path=docs/speculative.md&per_page=3")
    note("=== llama.cpp commits for docs/speculative.md (HTTP %d)" % st)
    for c in json.loads(body):
        note("sha=%s date=%s subject=%s" % (
            c["sha"][:10], c["commit"]["author"]["date"], c["commit"]["message"].splitlines()[0][:110]))
except Exception as e:
    fail += 1
    note("FAIL speculative.md commits: %r" % e)

try:
    st, body = get("https://api.github.com/repos/ggml-org/llama.cpp/commits?sha=main&per_page=1")
    d = json.loads(body)[0]
    note("=== llama.cpp main tip: sha=%s date=%s" % (d["sha"], d["commit"]["author"]["date"]))
except Exception as e:
    fail += 1
    note("FAIL llama main tip: %r" % e)

try:
    st, body = get("https://api.github.com/repos/Niko1221/Strata/issues/5238")
    i = json.loads(body)
    note("=== Strata#%d HTTP %d" % (i.get("number", 5238), st))
    note("title=%s" % i["title"])
    note("state=%s created=%s closed=%s comments=%d" % (
        i["state"], i["created_at"], i.get("closed_at"), i["comments"]))
    note("labels=%s" % ",".join(l["name"] for l in i.get("labels", [])))
    note("--- body (первые 2600 симв.) ---")
    note((i.get("body") or "")[:2600])
except Exception as e:
    fail += 1
    note("FAIL Strata#5238: %r" % e)

try:
    st, body = get("https://api.github.com/repos/Niko1221/Strata/issues/5238/comments?per_page=20")
    cs = json.loads(body)
    note("=== Strata#5238 comments HTTP %d count=%d" % (st, len(cs)))
    for c in cs:
        note("--- %s %s" % (c["user"]["login"], c["created_at"]))
        note((c.get("body") or "")[:1800])
except Exception as e:
    fail += 1
    note("FAIL Strata#5238 comments: %r" % e)

for path in ("src/core/pinned.cu", "include/strata/core/pinned.hpp"):
    try:
        st, body = get("https://api.github.com/repos/Niko1221/Strata/contents/" + path + "?ref=main")
        d = json.loads(body)
        note("=== %s HTTP %d sha=%s size=%s lastmod=%s" % (path, st, d.get("sha"), d.get("size"), d.get("last_modified")))
    except Exception as e:
        fail += 1
        note("FAIL %s: %r" % (path, e))

try:
    st, body = get("https://api.github.com/repos/Niko1221/Strata/commits"
                   "?path=src/core/pinned.cu&per_page=3")
    note("=== commits for src/core/pinned.cu HTTP %d" % st)
    for c in json.loads(body):
        note("sha=%s date=%s subject=%s" % (
            c["sha"][:10], c["commit"]["author"]["date"], c["commit"]["message"].splitlines()[0][:110]))
except Exception as e:
    fail += 1
    note("FAIL pinned.cu commits: %r" % e)

# MTP в апстриме Strata: ищем issue/discussion по названию
for q in ("mtp+in:title", "draft+in:title"):
    try:
        st, body = get("https://api.github.com/search/issues?q=repo:Niko1221/Strata+" + q + "&per_page=8&sort=created&order=desc")
        d = json.loads(body)
        note("=== search %s HTTP %d total=%s" % (q, st, d.get("total_count")))
        for it in d.get("items", []):
            note("#%s [%s] %s | closed=%s | %s" % (
                it["number"], it["state"], it["title"][:90], it.get("closed_at"), it["html_url"]))
    except Exception as e:
        fail += 1
        note("FAIL search %s: %r" % (q, e))

with open(OUT, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(lines) + "\n")
with open(RC, "w", encoding="utf-8") as f:
    f.write("rc=%d fail=%d lines=%d\n" % (0, fail, len(lines)))
