"""Пересъёмка двух пунктов базы W6 (план #94, ответ A на письмо по откате раунда 33).

Печкает корень разрешения вместе с числом - этого не хватало в прошлом съёме:
1. inline-призраки: записи каталога data.js, у которых нет файла на диске;
2. словарь tag-catalog.json по трём пинам - сколько ключей в блоке tags, сколько верхнего
   уровня, и живут ли три названных ключа.

Запуск: python plan94_w6_ghost_and_dict.py [корень-канона]
Только чтение; никаких записей в канон (PYTHONDONTWRITEBYTECODE обязан стоять в окружении).
"""
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "C:/Projects/Strata-3060Ti")
DOCS = ROOT / "docs"
sys.path.insert(0, str(DOCS))
import build_manifest as bm  # живой резолвер путей канона

PINS = [("до раунда 33", "b23a7d7^"), ("после раунда 33", "b23a7d7"),
        ("откат", "29e824f"), ("HEAD", "HEAD")]
NAMED = ["topic:inbox", "topic:srp", "topic:xswitcher"]

raw = (DOCS / "data.js").read_text(encoding="utf-8", errors="replace")
recs = json.loads(raw.split("window.STRATA_DOCS =", 1)[1].rsplit(";", 1)[0])
print("корень разрешения:", str(ROOT), "| DOCS:", bm.DOCS)
print("записей каталога:", len(recs))

missing, inline_missing = [], []
for r in recs:
    rel = str(r.get("path") or "")
    if not rel:
        continue
    p = bm.abs_path(rel)
    if not os.path.isfile(p):
        missing.append((rel, bool(r.get("inline")), p))
        if r.get("inline"):
            inline_missing.append(rel)
print("отсутствующих целей: %d из %d | из них inline: %d" % (len(missing), len(recs), len(inline_missing)))
for rel, inl, p in missing[:25]:
    print("   нет:", rel, "| inline", inl, "| резолвится в", p)

# где реально лежат названные A имена
print("проверка названных целей:")
for rel in ["../engine/docs/research/README.md", "../engine/docs/research/routing-sync.md",
            "../engine/docs/research/mtp-only-prompt.md", "../engine/docs/profile-q36.md",
            "../harness/reports/README.md", "../harness/reports/profiles.md"]:
    p = bm.abs_path(rel)
    print("   %s -> %s (%s)" % (rel, os.path.isfile(p), p))
res = bm.abs_path("../engine/docs/research")
names = sorted(os.listdir(res)) if os.path.isdir(res) else []
print("каталог engine/docs/research: %s, файлов .md: %d" % (os.path.isdir(res),
      sum(1 for n in names if n.endswith(".md"))))
print("   первые 6 имён:", names[:6])


def blob(rev):
    r = subprocess.run(["git", "-C", str(DOCS), "show", "%s:tag-catalog.json" % rev],
                       capture_output=True)
    if r.returncode != 0:
        return None
    return r.stdout.decode("utf-8", "replace")


for label, rev in PINS:
    txt = blob(rev)
    if txt is None:
        print("%-16s %s: файла нет в этом коммите" % (label, rev))
        continue
    d = json.loads(txt)
    tags = d.get("tags") or {}
    top = [k for k in d if k != "tags"]
    live = [n for n in NAMED if n in tags]
    print("%-16s %s: %d Б | ключей в блоке tags %d | верхний уровень %d %s | названных живых %d %s"
          % (label, rev, len(txt.encode("utf-8")), len(tags), len(top), sorted(top),
             len(live), live))
