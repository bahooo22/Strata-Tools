import hashlib
import json
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")

GLM = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-30_session/docs-article-tags"
D4 = os.path.join(GLM, "D4")
MINE = r"C:/Projects/Strata-3060Ti/tmp/docs-article-tags/docs"
REPORT = os.path.join(GLM, "s13-report-pinG.md")


def sha256(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def blobsha(path):
    with open(path, "rb") as fh:
        data = fh.read()
    return hashlib.sha1(b"blob %d\x00" % len(data) + data).hexdigest()[:7], len(data)


# 1) её таблица из s13-отчёта
text = open(REPORT, encoding="utf-8").read()
rows = re.findall(r"^([0-9a-f]{64})\s+(\d+)\s+(\S+)\s*$", text, re.M)
print("ЕЁ ТАБЛИЦА: строк", len(rows))

# 2) моя мерка 12 файлов (D4/s10_sha256_12.txt) + пересчёт по рабочему дереву
mine_file = os.path.join(D4, "s10_sha256_12.txt")
print("s10_sha256_12.txt:", "есть" if os.path.exists(mine_file) else "НЕТ",
      os.path.getsize(mine_file) if os.path.exists(mine_file) else "")
mine_from_log = {}
if os.path.exists(mine_file):
    for line in open(mine_file, encoding="utf-8"):
        m = re.match(r"\s*(\S+)\s+(\d+) B\s+sha256 ([0-9a-f]{64})", line)
        if m:
            mine_from_log[m.group(1).replace("\\", "/")] = (m.group(3), int(m.group(2)))
print("строк в моей мерке:", len(mine_from_log))

SUB = {
    "tag-catalog.json": "tag-catalog.json",
    "article-tags.json": "article-tags.json",
    "article-tags.review.json": "article-tags.review.json",
    "tag_migrate.py": "tag_migrate.py",
    "tag-migration-report.md": "tag-migration-report.md",
    "tag-migration-report.json": "tag-migration-report.json",
    "build_manifest.py": "build_manifest.py",
    "app.js": "app.js",
    "projects.js": "projects.js",
    "style.css": "style.css",
    "tests/test_tag_catalog.py": "tests/test_tag_catalog.py",
    "tests/test_projects.js": "tests/test_projects.js",
}
ok = bad = 0
for digest, size, name in rows:
    key = name
    if key == "data.js":
        print(f"  пропуск (сборка A): {key}")
        continue
    rel = SUB.get(key)
    if rel is None:
        print(f"  НЕИЗВЕСТНОЕ ИМЯ: {key}")
        bad += 1
        continue
    p = os.path.join(MINE, rel.replace("/", os.sep))
    live = sha256(p)
    log = mine_from_log.get(rel) or mine_from_log.get(rel.split("/")[-1])
    a = "дерево=" + ("OK" if live == digest else "РАЗЛИЧИЕ")
    b = "мой-лог=" + ("OK" if log and log[0] == digest and log[1] == int(size) else "РАЗЛИЧИЕ")
    if live == digest and log and log[0] == digest and log[1] == int(size):
        ok += 1
    else:
        bad += 1
    print(f"  {key}: её{digest[:12]} {size} | {a} {b}")
print(f"ИТОГ совпадений: {ok}, расхождений: {bad}")

# 3) её accept-артефакт
for cand in ("accept-pinG/accept-final.json", "accept-pinG\\accept-final.json"):
    ap = os.path.join(GLM, cand.replace("/", os.sep))
    if os.path.exists(ap):
        break
else:
    hits = subprocess.run(["find", GLM.replace("/", "\\"), "-name", "accept-final.json"],
                          capture_output=True, text=True, shell=False).stdout
    ap = None
    print("accept-final.json не найден по пути, поиск:", hits.strip()[:400])
if ap:
    raw = open(ap, "rb").read()
    doc = json.loads(raw.decode("utf-8"))
    print("accept-pinG:", ap)
    print("  sha256[:12]", hashlib.sha256(raw).hexdigest()[:12], "байт", len(raw))
    print("  passed =", doc.get("passed"), "| ключи:", list(doc)[:8])
    steps = doc.get("steps") or doc.get("phases") or []
    if isinstance(steps, list):
        for st in steps:
            if isinstance(st, dict):
                print("   ", st.get("name"), "rc=", st.get("rc"), "ok=", st.get("ok"))
            else:
                print("   ", st)
elif os.path.exists(ap if ap else ""):
    pass

# 4) когда реально был записан PATCH: mtime моих журналов S10
print("\nЖУРНАЛЫ S10 (mtime, байт):")
for nm in sorted(os.listdir(D4)):
    if nm.startswith("s10_"):
        st = os.stat(os.path.join(D4, nm))
        print(f"  {nm}: {st.st_mtime:.0f} -> ", end="")
        import datetime
        print(datetime.datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"), st.st_size)
rec = os.path.join(D4, "s10_record_patch.txt")
if os.path.exists(rec):
    print("\ns10_record_patch.txt содержимое:")
    print(open(rec, encoding="utf-8", errors="replace").read()[:900])
print("\nblob/размер текущих двух правленых файлов:")
for rel in ("tag_migrate.py", "tests/test_tag_catalog.py"):
    p = os.path.join(MINE, rel.replace("/", os.sep))
    print("  ", rel, blobsha(p))
