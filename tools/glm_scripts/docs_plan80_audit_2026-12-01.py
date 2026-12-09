"""Аудит плана docs-article-tags-2026-11-30.md по фактическому дереву docs.

Режим только чтения: ничего не пишет в канон, только печатает сводку.
Запуск: python -X utf8 docs_plan80_audit_2026-12-01.py [--json out.json]
"""
import io
import json
import os
import re
import subprocess
import sys

DOCS = r"C:/Projects/Strata-3060Ti/docs"
NL = "\n"
out = []


def say(*a):
    out.append(" ".join(str(x) for x in a))


def rd(rel):
    with io.open(os.path.join(DOCS, rel), encoding="utf-8") as f:
        return f.read()


def sh(args):
    p = subprocess.run(args, cwd=DOCS, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


# --- 1. носители модели данных -------------------------------------------
say("## 1. модель данных")
for rel in ("tag-catalog.json", "article-tags.json", "article-tags.review.json",
            "tag-migration-report.json", "tag-migration-report.md", "tag_migrate.py",
            "build_manifest.py", "projects.js", "app.js", "style.css", "index.html",
            "data.js", "tag-sphere.js"):
    p = os.path.join(DOCS, rel)
    say("файл", rel, "есть" if os.path.exists(p) else "НЕТ",
        os.path.getsize(p) if os.path.exists(p) else "-")

cat = json.loads(rd("tag-catalog.json"))
reg = json.loads(rd("article-tags.json"))
rev = json.loads(rd("article-tags.review.json"))
rep = json.loads(rd("tag-migration-report.json"))
say("tag-catalog: верхние ключи", sorted(cat.keys())[:8])
tags = cat.get("tags") if isinstance(cat.get("tags"), dict) else None
say("tag-catalog: поле tags это dict?", tags is not None,
    "| ключей", len(cat) if tags is None else len(tags))
sample_key = (list(cat.keys())[0] if tags is None else list(tags.keys())[0])
sample = cat[sample_key] if tags is None else tags[sample_key]
say("tag-catalog: пример", sample_key, "->", json.dumps(sample, ensure_ascii=False)[:260])
say("article-tags: version", reg.get("version"), "| верхние ключи", sorted(reg.keys())[:8])
say("article-tags: записей", len(reg.get("tags", {})), "| exempt",
    len(reg.get("exempt", {}) or reg.get("exempt_paths", []) or []))
say("review: тип", type(rev).__name__,
    "| записей", len(rev),
    "| пример", json.dumps(rev[0] if isinstance(rev, list) else list(rev.items())[:1], ensure_ascii=False)[:240])
say("report: верхние ключи", sorted(rep.keys())[:12])

# --- 2. data.js: теги в записях ------------------------------------------
say(NL + "## 2. data.js")
raw = rd("data.js")
markers = re.findall(r"^window\.(STRATA_[A-Z_]+)\s*=", raw, re.M)
say("маркеры", markers)


def array_at(name):
    m = re.search(r"^window\.%s\s*=\s*" % name, raw, re.M)
    i = m.end()
    depth = 0
    in_str = 0
    esc = False
    j = i
    while j < len(raw):
        c = raw[j]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == in_str:
                in_str = 0
        elif c in "\"'":
            in_str = c
        elif c == "[":
            depth += 1
        elif c == "]":
            depth -= 1
            if depth == 0:
                return json.loads(raw[i:j + 1])
        j += 1
    raise SystemExit("не закрыт массив " + name)


docs = array_at("STRATA_DOCS")
say("документов", len(docs))
fields = sorted({k for d in docs[:400] for k in d.keys()})
say("поля записи", fields)
with_tags = [d for d in docs if d.get("tags")]
no_tags = [d for d in docs if not d.get("tags")]
say("с непустым tags", len(with_tags), "| без tags", len(no_tags))
sizes = {}
for d in with_tags:
    sizes[len(d["tags"])] = sizes.get(len(d["tags"]), 0) + 1
say("распределение |tags|", sorted(sizes.items()))
over = [d["path"] for d in docs if len(d.get("tags") or []) > 6]
say("больше 6 тегов (лимит плана)", len(over), over[:5])

# служебные префиксы в облаке
pref = {}
for d in docs:
    for t in d.get("tags") or []:
        p = t.split(":", 1)[0] + ":*" if ":" in t else "без-префикса"
        pref[p] = pref.get(p, 0) + 1
say("префиксы тегов в реестре", sorted(pref.items(), key=lambda x: -x[1]))

# замкание на словарь
keys = set(tags.keys()) if tags else set(cat.keys())
orphans = sorted({t for d in docs for t in (d.get("tags") or []) if t not in keys})
say("тегов статей вне словаря", len(orphans), orphans[:5])
unused = sorted(k for k in keys if not any(k in (d.get("tags") or []) for d in docs))
say("ключей словаря без статей", len(unused), unused[:8])

# --- 3. exempt: причина у каждого ---------------------------------------
say(NL + "## 3. exempt")
ex = reg.get("exempt") or {}
paths_ex = sorted(ex.keys()) if isinstance(ex, dict) else sorted(ex)
say("exempt путей", len(paths_ex))
no_reason = [p for p, v in (ex.items() if isinstance(ex, dict) else []) if not (v or "").strip()]
say("exempt без причины", len(no_reason), no_reason[:5])
kinds = {}
for p in paths_ex:
    top = p.split("/", 1)[0]
    ext = os.path.splitext(p)[1]
    kinds[(top, ext)] = kinds.get((top, ext), 0) + 1
say("род exempt-путей (топ, расширение)", sorted(kinds.items(), key=lambda x: -x[1])[:12])
md = rd("tag-migration-report.md")
say("отчёт .md строк", len(md.splitlines()), "| содержит слово exempt", "exempt" in md.lower())

# --- 4. валидаторы гейтов -------------------------------------------------
say(NL + "## 4. гейты")
for label, args in (("build_manifest --check", [sys.executable, "-X", "utf8", "build_manifest.py", "--check"]),
                    ("tag_migrate --check", [sys.executable, "-X", "utf8", "tag_migrate.py", "--check"]),
                    ("tag_migrate --selftest", [sys.executable, "-X", "utf8", "tag_migrate.py", "--selftest"]),
                    ("pytest tests -q", [sys.executable, "-X", "utf8", "-m", "pytest", "tests", "-q"])):
    rc, txt = sh(args)
    tail = [l for l in txt.splitlines() if l.strip()][-3:]
    say(label, "rc=", rc, "| хвост:", " / ".join(t[:150] for t in tail))

# падает ли --check на битых тегах (controlled probe на копии дерева)
import shutil
import tempfile
tmp = tempfile.mkdtemp(prefix="docs80probe_")
try:
    keep = ("build_manifest.py", "article-tags.json", "tag-catalog.json", "manifest.js", "data.js")
    for f in keep:
        s = os.path.join(DOCS, f)
        if os.path.exists(s):
            shutil.copy2(s, os.path.join(tmp, f))
    p = os.path.join(tmp, "article-tags.json")
    data = json.loads(io.open(p, encoding="utf-8").read())
    if tags is not None:
        first = sorted(data["tags"].keys())[0]
    else:
        first = sorted(data["tags"].keys())[0]
    data["tags"][first] = ["topic:no-such-key-probe"]
    io.open(p, "w", encoding="utf-8").write(json.dumps(data, ensure_ascii=False))
    rc, txt = sh([sys.executable, "-X", "utf8", "build_manifest.py", "--check"])
    say("controlled probe: неизвестный ключ -> rc=", rc, "ожидаем ненулевой |",
        " / ".join([l[:150] for l in txt.splitlines() if l.strip()][-2:]))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# --- 5. режим предложения тегов и аргументы ------------------------------
say(NL + "## 5. режимы tag_migrate")
mtxt = rd("tag_migrate.py")
say("add_argument", re.findall(r'add_argument\("([^"]+)"', mtxt))
say("упоминание --suggest-tags", "--suggest-tags" in mtxt, "| --suggest", "--suggest" in mtxt)
btxt = rd("build_manifest.py")
say("build_manifest add_argument", re.findall(r'add_argument\("([^"]+)"', btxt)[:20])
say("build_manifest читает catalog/registry",
    "tag-catalog.json" in btxt, "article-tags.json" in btxt)

# --- 6. веса источников миграции ----------------------------------------
say(NL + "## 6. веса источников")
w = re.findall(r'(?m)^\s*([A-Za-z_]{3,24})\s*:\s*([0-9]+(?:\.[0-9]+)?)\b', mtxt)
say("пар число-вес в tag_migrate", w[:24])
say("маркеры источников", [k for k in ("title", "summary", "headings", "path", "body", "h3") if k in mtxt])

# --- 7. UI: входные данные облака и рендер тегов -------------------------
say(NL + "## 7. UI")
ptxt = rd("projects.js")
say("projects.js: articleTags", ptxt.count("articleTags"),
    "| doc.tags", len(re.findall(r"\btags\b", ptxt)),
    "| строк", len(ptxt.splitlines()))
atxt = rd("app.js")
say("app.js: tchip", atxt.count("tchip"), "| sec-chip", atxt.count("sec-chip"),
    "| StrataTagSphere", atxt.count("StrataTagSphere"),
    "| articleTags", atxt.count("articleTags"))
say("app.js: селекторы с chip",
    sorted({s for s in re.findall(r"querySelectorAll\('([^']{0,60})'\)", atxt) if "chip" in s or "tag" in s})[:8])
linehits = {}
for needle in ("els.query", "searchIndex", "haystack", "d.tags", "tags.join", "caption"):
    linehits[needle] = atxt.count(needle)
say("app.js счётчики", linehits)
sst = rd("style.css")
say("style.css: .tchip", sst.count(".tchip"), "| prefers-reduced-motion",
    sst.count("prefers-reduced-motion"), "| строк", len(sst.splitlines()))
say("app.js: prefers-reduced-motion", atxt.count("prefers-reduced-motion"),
    "| aria-label", atxt.count("aria-label"), "| tabIndex", atxt.count("tabIndex"),
    "| role=", atxt.count("role"))

# --- 8. бессерверность ---------------------------------------------------
say(NL + "## 8. file://")
for f in ("app.js", "projects.js", "index.html", "data.js"):
    t = rd(f)
    say(f, "fetch(", t.count("fetch("), "| XMLHttpRequest", t.count("XMLHttpRequest"),
        "| import(", t.count("import("), "| http://", len(re.findall(r"http://", t)),
        "| https://", len(re.findall(r"https://", t)))

io.open("CONSOLE", "w", encoding="utf-8").write("") if False else None
text = NL.join(out)
sys.stdout.reconfigure(encoding="utf-8")
print(text)
if "--json" in sys.argv:
    i = sys.argv.index("--json")
    io.open(sys.argv[i + 1], "w", encoding="utf-8").write(json.dumps(
        {"lines": out}, ensure_ascii=False, indent=1))
