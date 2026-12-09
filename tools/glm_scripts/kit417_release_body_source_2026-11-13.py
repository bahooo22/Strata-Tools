#!/usr/bin/env python
# Первичник тела релиза kit-2026-11-13: печатается дословно, чтобы знать, какие числа в нём править
# после перезаписи ассета прогоном 12. Анонимно, без токена. rc=2 - если тело не прочитано.
import json
import sys
import urllib.error
import urllib.request

TAG = sys.argv[1] if len(sys.argv) > 1 else "kit-2026-11-13"
URL = "https://api.github.com/repos/bahooo22/Strata/releases/tags/%s" % TAG
UA = {"User-Agent": "kit-release-body-source", "Accept": "application/vnd.github+json"}
try:
    with urllib.request.urlopen(urllib.request.Request(URL, headers=UA), timeout=60) as r:
        data = json.load(r)
except (urllib.error.URLError, urllib.error.HTTPError) as exc:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ:", exc)
    sys.exit(2)

body = data.get("body") or ""
print("релиз id=%s тег=%s байт тела=%s строк=%d" % (
    data.get("id"), data.get("tag_name"), len(body.encode("utf-8")), body.count("\n") + 1))
for a in data.get("assets", []):
    print("ассет id=%s %s size=%s state=%s скачиваний=%s обновлён=%s" % (
        a.get("id"), a.get("name"), a.get("size"), a.get("state"),
        a.get("download_count"), a.get("updated_at")))
print("=== ТЕЛО ДОСЛОВНО ===")
for i, ln in enumerate(body.split("\n"), 1):
    print("%3d|%s" % (i, ln))

# Первичник тела нужен не только в выводе: #358 переписывает тело, опираясь на прежний текст
# дословно, поэтому он сохраняется файлом и сверяется по размеру.
OUT = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-13_session/release-body-%s.txt" % TAG
with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
    fh.write(body)
print("первичник сохранён: %s (%d байт)" % (OUT, len(body.encode("utf-8"))))
