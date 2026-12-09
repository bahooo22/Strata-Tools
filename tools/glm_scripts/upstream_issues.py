"""Открытые issues репозитория через GitHub REST (без MCP и без токена).

    python upstream_issues.py owner/repo [фильтр-слово ...]

Печатает по строке на issue: номер, дата обновления, метки, заголовок.
Фильтр (если задан) оставляет issues, где слово встречается в заголовке или теле.
"""
import json
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

repo = sys.argv[1]
words = [w.lower() for w in sys.argv[2:]]
url = ("https://api.github.com/repos/%s/issues?state=open&per_page=100&sort=updated&direction=desc"
       % repo)
req = urllib.request.Request(url, headers={
    "User-Agent": "strata-fork-check",
    "Accept": "application/vnd.github+json",
})
with urllib.request.urlopen(req, timeout=60) as r:
    items = json.load(r)

out = 0
for it in items:
    if "pull_request" in it:
        continue
    text = (it.get("title", "") + " " + (it.get("body") or "")).lower()
    if words and not any(w in text for w in words):
        continue
    labels = ",".join(l["name"] for l in it.get("labels", []))
    print("%6d  %s  [%s]  %s" % (it["number"], it["updated_at"][:10], labels, it["title"]))
    out += 1
print("ИТОГО: %d из %d открытых записей" % (out, len(items)))
