import hashlib
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")

CANON = "C:/Projects/Strata-3060Ti/docs"
PIN = "C:/Projects/Strata-3060Ti/_pinGdocs"
SHA = "98d53b8fd3996c9f93150c0b48749eb89e94e721"
FILES = [
    "app.js", "build_manifest.py", "data.js", "projects.js", "style.css",
    "tests/test_projects.js", "article-tags.json", "article-tags.review.json",
    "tag-catalog.json", "tag-migration-report.json", "tag-migration-report.md",
    "tag_migrate.py", "tests/test_tag_catalog.py",
]
MINE = {
    "app.js": ("d99bf401e4fc", 62718),
    "build_manifest.py": ("b05c8da6c41a", 47149),
    "projects.js": ("c34590f4a4df", 11816),
    "style.css": ("b49292209d63", 28062),
    "tests/test_projects.js": ("e89dd8985baf", 8292),
    "article-tags.json": ("891cf05ffd0f", 156901),
    "article-tags.review.json": ("c401749cb8e0", 915725),
    "tag-catalog.json": ("07fd4761a889", 14528),
    "tag-migration-report.json": ("b75c953bb64a", 1561871),
    "tag-migration-report.md": ("ad8d3cfca196", 16318),
    "tag_migrate.py": ("e65bb486bae9", 49999),
    "tests/test_tag_catalog.py": ("273f2785f3de", 36276),
}


def git(args, cwd=CANON):
    r = subprocess.run(["git", "-C", cwd] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


rc, out = git(["rev-parse", "HEAD"])
print("HEAD канона:", out.strip(), "rc=", rc)
rc, out = git(["log", "-1", "--format=%H|%an|%ad|%s", "--date=iso-strict", SHA])
print("коммит:", out.strip()[:220])
rc, out = git(["status", "--porcelain"])
lines = [x for x in out.splitlines() if x.strip()]
print("грязных строк в дереве канона:", len(lines), "| первые:", lines[:3])
rc, out = git(["show", "--numstat", "--format=", SHA])
add = dele = 0
cnt = 0
for line in out.splitlines():
    m = re.match(r"^(\d+|-)\t(\d+|-)\t(.+)$", line)
    if m:
        cnt += 1
        add += int(m.group(1)) if m.group(1) != "-" else 0
        dele += int(m.group(2)) if m.group(2) != "-" else 0
print("numstat: файлов", cnt, "добавлено", add, "удалено", dele)
rc, out = git(["show", "--stat", "--format=", SHA])
print("итог строкой:", [x for x in out.splitlines() if "changed" in x][-1:] or "нет итога")
rc, out = git(["show", "--name-status", "--format=", SHA])
for line in out.splitlines():
    if line.strip():
        print("   ", line)

eq = ne = 0
tot = 0
for rel in FILES:
    p = os.path.join(PIN, rel.replace("/", os.sep))
    pin_sha = hashlib.sha256(open(p, "rb").read()).hexdigest() if os.path.exists(p) else "НЕТ В ПИНЕ"
    r = subprocess.run(["git", "-C", CANON, "cat-file", "blob", "%s:%s" % (SHA, rel)],
                       capture_output=True)
    canon_sha = hashlib.sha256(r.stdout).hexdigest() if r.returncode == 0 else "НЕТ В КОММИТЕ"
    same = pin_sha == canon_sha
    eq += 1 if same else 0
    ne += 0 if same else 1
    tot += os.path.getsize(p) if os.path.exists(p) else 0
    note = ""
    if rel in MINE:
        want, size = MINE[rel]
        note = " | мой SHA %s, размер %d" % ("совпал" if pin_sha.startswith(want) else "РАЗЛИЧИЕ", size)
        if os.path.exists(p) and os.path.getsize(p) != size:
            note += " РАЗМЕР ИНОЙ %d" % os.path.getsize(p)
    print("  %s: канон=пин %s%s" % (rel, "OK" if same else "РАЗЛИЧИЕ", note))
print("ИТОГ побайтово: равны", eq, "различаются", ne, "| байт 13 файлов", tot)

STATE = "C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox/docs/workflow/state.json"
import json
d = json.load(open(STATE, encoding="utf-8"))
t = d["tasks"]["DOC-ARTICLE-TAGS"]
print("реестр: gate =", t["gate"], "| integration =", t.get("integration"),
      "| review.verdict =", t["review"].get("verdict"), "| reviewer =", str(t["review"].get("reviewer"))[:8])
print("  REVIEW_REPORT sha =", str(t["artifacts"]["REVIEW_REPORT"].get("sha256"))[:12],
      "status =", t["artifacts"]["REVIEW_REPORT"].get("status"))
EV = "C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox/docs/workflow/events.jsonl"
lines = open(EV, encoding="utf-8").read().splitlines()
print("событий в журнале:", len(lines))
for n, line in enumerate(lines, 1):
    e = json.loads(line)
    if e.get("event") in {"workflow-note", "review", "delivery-applied"}:
        print("  строка %d: %s автор=%s время=%s %s" % (
            n, e["event"], e.get("actor"), e.get("time"),
            (e.get("note") or e.get("verdict") or "")[:110]))
