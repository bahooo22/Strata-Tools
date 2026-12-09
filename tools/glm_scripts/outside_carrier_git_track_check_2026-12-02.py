"""Сверка путей вне носителя с git ls-files канона docs: кто отслеживается, а кто лежит только на диске.

Запуск: python -X utf8 outside_carrier_git_track_check_2026-12-02.py
"""

import json
import os
import subprocess
import sys

J = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-02_session/qoder-logs-coverage/article-bodies.json"
REPO = "C:/Projects/Strata-3060Ti/docs"
sys.stdout.reconfigure(encoding="utf-8")

out = subprocess.run(["git", "-C", REPO, "ls-files", "-z", "--full-name"],
                     capture_output=True, text=True, encoding="utf-8")
tracked = {p.replace("\\", "/") for p in out.stdout.split("\0") if p}
untracked = subprocess.run(["git", "-C", REPO, "ls-files", "-z", "--others", "--exclude-standard"],
                           capture_output=True, text=True, encoding="utf-8")
on_disk_only = {p.replace("\\", "/") for p in untracked.stdout.split("\0") if p}
d = json.load(open(J, encoding="utf-8"))
paths = [o["path"] for o in d.get("outsideList") or []]
in_git = [p for p in paths if p in tracked]
disk_only = [p for p in paths if p in on_disk_only]
unknown = [p for p in paths if p not in tracked and p not in on_disk_only]
print("файлов вне носителя:", len(paths))
print("  отслеживаются git (восстановимы из коммита):", len(in_git))
print("  только на диске (untracked, потеряны при удалении):", len(disk_only))
print("  не найдены ни в tracked, ни в untracked:", len(unknown))
for label, lst in (("только-на-диске", disk_only), ("не-найдены", unknown)):
    if lst:
        print(label, "первые 10:")
        for p in lst[:10]:
            print("   ", p)
top = {}
for p in in_git:
    seg = "/".join(p.split("/")[:2])
    top[seg] = top.get(seg, 0) + 1
print("каталоги-носители (первые 2 сегмента, топ 10):")
for k, v in sorted(top.items(), key=lambda kv: -kv[1])[:10]:
    print("   %-40s %d" % (k, v))
print("HEAD:", subprocess.run(["git", "-C", REPO, "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True).stdout.strip())
print("всего tracked в каноне:", len(tracked))
print("реальный корень git:", os.path.abspath(REPO))
