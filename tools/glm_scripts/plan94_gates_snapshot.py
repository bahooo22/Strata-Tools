"""Снапшот приёмочных гейтов витрины docs одним прогоном (шаг 6/10/13 плана #94).

Печатает и пишет в файл: HEAD и состояние дерева, build_manifest.py --check /
--check-budget, tag_migrate.py --check, съём четырёх словарей тегов и размера
каталога. pytest сюда не входит — он идёт отдельным прогоном и отдельной строкой
в журнале, потому что занимает минуту.

Флаги расширения (по умолчанию новые гейты не запускаются, вывод прежнего
прогона не меняется): --links и --privacy добавляют build_manifest.py
--check-links и --privacy, --distill добавляет --selftest / --check /
--check-titles на носителе дерева, --workflow добавляет validate реестра-клона,
--tags-gaps добавляет выборку площади R3/W3 (каталожные пути без канонических
topic:* и среди них авто-статьи) с записью маскированного списка.

Запуск: python -X utf8 plan94_gates_snapshot.py [--out ФАЙЛ_ЛОГА] [--docs ПУТЬ]
Код возврата 0, только если все вызванные гейты вернули rc=0.
"""

import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")

ap = argparse.ArgumentParser()
ap.add_argument("--out", default="")
ap.add_argument("--selftest", action="store_true", help="канарейки выборки тег-площади на синтетике")
ap.add_argument("--tags-gaps", action="store_true", help="площадь R3/W3: пути без канонических тегов")
ap.add_argument("--gaps-out", default="", help="куда положить JSON со списком (маскированным)")
ap.add_argument("--docs", default=r"C:/Projects/Strata-3060Ti/docs")
ap.add_argument("--links", action="store_true", help="build_manifest.py --check-links")
ap.add_argument("--privacy", action="store_true", help="build_manifest.py --privacy")
ap.add_argument("--distill", action="store_true", help="три режима distill_jsonl.py на носителе дерева")
ap.add_argument("--workflow", action="store_true", help="workflow.py validate для трека LOG-DISTILL-94")
ap.add_argument("--titles-path", default="", help="вход --check-titles (без него режим пропускается)")
ap.add_argument("--engine", default=r"C:/Projects/Strata-3060Ti/engine", help="каталог ядра с tools/workflow")
ap.add_argument("--repo", default=r"C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox",
                help="реестр-клон с журналом трека")
ap.add_argument("--task", default="LOG-DISTILL-94", help="идентификатор трека в реестре")
a = ap.parse_args()
DOCS = pathlib.Path(a.docs)
lines = []
failures = []


def emit(text):
    lines.append(text)
    print(text)


def run(argv):
    r = subprocess.run(argv, cwd=str(DOCS), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    out = (r.stdout or "") + (r.stderr or "")
    return r.returncode, out


def head_tail(text, n=4, width=300):
    body = []
    for x in text.split("\n"):
        if not x.strip():
            continue
        body.append(x if len(x) <= width else x[:width] + " …[строка обрезана меркой, всего %d знаков]" % len(x))
    if len(body) <= 2 * n:
        return body
    return body[:n] + ["… (%d строк пропущено) …" % (len(body) - 2 * n)] + body[-n:]


def mask_rel(rel):
    """Имя авто-статьы — фрагмент реплики человека (п. 5), поэтому в печати остаётся
    только секция и хвост-хеш: форма совпадает с plan94_inline_reason_venn.mask_path."""
    parts = rel.replace("\\", "/").split("/")
    stem = re.sub(r"\.(md|en\.md)$", "", parts[-1], flags=re.I)
    tail = stem[-6:] if len(stem) >= 6 else stem
    return "/".join(parts[:-1] + ["…-" + tail])


def tag_gaps(paths, reg, auto):
    """Выборка площади R3/W3: каталожные пути без канонических topic:* и её разрез."""
    tagged = {p for p, v in reg.get("tags", {}).items() if v}
    exempt_raw = reg.get("exempt", {})
    exempt = set(exempt_raw) if not isinstance(exempt_raw, dict) else set(exempt_raw)
    untagged = [p for p in paths if p not in tagged]
    auto_set = set(auto)
    return {
        "записей": len(paths),
        "путей с тегами": len([p for p in paths if p in tagged]),
        "exempt в реестре": len(exempt),
        "exempt среди каталога": len([p for p in paths if p in exempt]),
        "без тегов": len(untagged),
        "без тегов и вне exempt": len([p for p in untagged if p not in exempt]),
        "авто-статей": len([p for p in paths if p in auto_set]),
        "авто с тегами": len([p for p in paths if p in auto_set and p in tagged]),
        "авто без тегов": len([p for p in untagged if p in auto_set]),
        "рукописных без тегов": len([p for p in untagged if p not in auto_set]),
        "список без тегов": sorted(untagged),
    }


def selftest():
    """Канарейки выборки: детект нетегированного, exempt-непересечение, маска, негатив."""
    ok = True
    reg = {"tags": {"a/one.md": ["topic:x"], "a/empty.md": [], "b/two.md": ["topic:y"]},
           "exempt": ["c/skip.md"]}
    paths = ["a/one.md", "a/empty.md", "b/two.md", "c/skip.md", "d/three.md"]
    auto = ["a/empty.md", "d/three.md"]
    g = tag_gaps(paths, reg, auto)
    t1 = g["без тегов"] == 3 and g["путей с тегами"] == 2
    t2 = g["без тегов и вне exempt"] == 2
    t3 = g["авто без тегов"] == 2 and g["рукописных без тегов"] == 1
    t4 = g["список без тегов"] == ["a/empty.md", "c/skip.md", "d/three.md"]
    t5 = mask_rel("measurements/2026-11-04-как-нам-быстро-посчитать-dd074a.md") == \
        "measurements/…-dd074a"
    t6 = not re.search(r"[А-Яа-яЁё]", mask_rel("measurements/2026-11-04-как-нам-быстро-dd074a.md"))
    raw = "measurements/2026-11-04-как-нам-быстро-посчитать-dd074a.md"
    t7 = bool(re.search(r"[А-Яа-яЁё]", raw)) and mask_rel(raw) != raw
    for name, val in (("К1 пустой список тегов = без тегов", t1),
                      ("К2 exempt не входит в «вне exempt»", t2),
                      ("К3 авто/рукописные разделяются", t3),
                      ("К4 список детерминирован и отсортирован", t4),
                      ("К5 маска даёт секция/…-хвост", t5),
                      ("К6 в маске нет кириллицы", t6),
                      ("К7 негативный контроль: незащищённый путь содержит кириллицу и меняется маской", t7)):
        print(("OK  " if val else "FAIL") + " " + name)
        ok = ok and bool(val)
    print("SELFTEST " + ("OK" if ok else "FAIL"))
    return 0 if ok else 1


if a.selftest:
    raise SystemExit(selftest())


def gate(argv, label, cwd=None, skip_note=""):
    if skip_note:
        emit("\n$ %s -> пропуск: %s" % (label, skip_note))
        return None, ""
    r = subprocess.run(argv, cwd=str(cwd or DOCS), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    out = (r.stdout or "") + (r.stderr or "")
    emit("\n$ %s -> rc=%d" % (label, r.returncode))
    for ln in head_tail(out):
        emit("  " + ln)
    if r.returncode != 0:
        failures.append(label)
    return r.returncode, out


emit("# снапшот гейтов docs снят %s" % time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
rc, out = run(["git", "rev-parse", "--short", "HEAD"])
head_sha = out.strip()
emit("HEAD docs = %s" % head_sha)
rc, out = run(["git", "status", "--short"])
emit("git status --short: %s" % ("пусто" if not out.strip() else out.strip()))

for name in ("--check", "--check-budget"):
    rc, out = run([sys.executable, "-X", "utf8", "build_manifest.py", name])
    emit("\n$ build_manifest.py %s -> rc=%d" % (name, rc))
    for ln in head_tail(out):
        emit("  " + ln)
    if rc != 0:
        failures.append("build_manifest %s" % name)

rc, out = run([sys.executable, "-X", "utf8", "tag_migrate.py", "--check"])
emit("\n$ tag_migrate.py --check -> rc=%d" % rc)
for ln in head_tail(out, 3):
    emit("  " + ln)
if rc != 0:
    failures.append("tag_migrate --check")

if a.links:
    gate([sys.executable, "-X", "utf8", "build_manifest.py", "--check-links"],
         "build_manifest.py --check-links")
if a.privacy:
    gate([sys.executable, "-X", "utf8", "build_manifest.py", "--privacy"],
         "build_manifest.py --privacy")
if a.distill:
    carrier = DOCS / "distill_jsonl.py"
    if carrier.exists():
        gate([sys.executable, "-X", "utf8", str(carrier), "--selftest"], "distill_jsonl.py --selftest")
        gate([sys.executable, "-X", "utf8", str(carrier), "--check"], "distill_jsonl.py --check")
        gate([sys.executable, "-X", "utf8", str(carrier), "--check-titles", "--path", a.titles_path],
             "distill_jsonl.py --check-titles", skip_note="" if a.titles_path else "нужен --titles-path")
    else:
        emit("\n$ distill_jsonl.py -> пропуск: носителя нет в %s" % DOCS)
if a.workflow:
    wf = pathlib.Path(a.engine) / "tools" / "workflow" / "workflow.py"
    gate([sys.executable, "-X", "utf8", str(wf), "validate", "--repo", a.repo,
          "--task-id", a.task], "workflow.py validate %s" % a.task, cwd=pathlib.Path(a.repo))

data = (DOCS / "data.js").read_text(encoding="utf-8")
reg = json.loads((DOCS / "article-tags.json").read_text(encoding="utf-8"))
cat = json.loads((DOCS / "tag-catalog.json").read_text(encoding="utf-8"))
reg_paths = reg["tags"]
reg_keys = {t for v in reg_paths.values() for t in v}
cat_keys = set(cat["tags"])
m = re.search(r"window\.STRATA_TAGS = (\{.*?\});", data, re.S)
built = set(json.loads(m.group(1))) if m else set()
emit("\nсловари тегов: канон путей=%d ключей=%d exempt=%d | tag-catalog ключей=%d | собранный STRATA_TAGS=%d"
     % (len(reg_paths), len(reg_keys), len(reg.get("exempt", {})), len(cat_keys), len(built)))
emit("ключи только в tag-catalog (сироты): %s" % (sorted(cat_keys - reg_keys) or "нет"))
emit("ключи только в собранном словаре: %s" % (sorted(built - reg_keys) or "нет"))
emit("ключи канона, отсутствующие в tag-catalog: %s" % (sorted(reg_keys - cat_keys) or "нет"))
for key in sorted(cat_keys - reg_keys):
    emit("  вхождений %r в data.js: %d (записей-носителей в каноне: 0)" % (key, data.count('"%s"' % key)))
emit("размер data.js = %d Б | article-tags.json = %d Б | tag-catalog.json = %d Б"
     % ((DOCS / "data.js").stat().st_size, (DOCS / "article-tags.json").stat().st_size,
        (DOCS / "tag-catalog.json").stat().st_size))

if a.tags_gaps:
    sys.path.insert(0, str(DOCS))
    try:
        import build_manifest as bm
    except Exception as exc:
        emit("\n$ площадь R3/W3 -> пропуск: живой build_manifest не импортирован (%s)" % exc)
        failures.append("импорт build_manifest")
        bm = None
    if bm is not None:
        recs = bm.read_data("STRATA_DOCS") or []
        inbox = bm.read_data("STRATA_INBOX", str(DOCS / "inbox-index.js")) or []
        auto = []
        for rec in inbox:
            ap_ = rec.get("adopted_path")
            if isinstance(ap_, str) and ap_:
                auto.append(ap_.replace("\\", "/"))
            dst = rec.get("dest")
            if isinstance(dst, list):
                auto.extend(x.replace("\\", "/") for x in dst if isinstance(x, str))
        paths = [r.get("path", "").replace("\\", "/") for r in recs if r.get("path")]
        g = tag_gaps(paths, reg, set(auto))
        user_hits = [p for p in g["список без тегов"] if "eXample" in p.lower()]
        emit("\nплощадь R3/W3 (пути каталога без канонических topic:*), снимок HEAD %s:" % head_sha)
        for key in ("записей", "путей с тегами", "exempt в реестре", "exempt среди каталога",
                    "без тегов", "без тегов и вне exempt", "авто-статей", "авто с тегами",
                    "авто без тегов", "рукописных без тегов"):
            emit("  %s = %d" % (key, g[key]))
        emit("  база плана: без тегов 229 (знаменатель 1231), авто без тегов 51 (= 414 - 363); "
             "расхождение знаменателя объясняется живостью каталога")
        by_sec = {}
        for p in g["список без тегов"]:
            head = p.split("/")[0] if not p.startswith("../") else "../engine"
            by_sec[head] = by_sec.get(head, 0) + 1
        emit("  разбивка «без тегов» по первому сегменту: %s"
             % ", ".join("%s %d" % (k, v) for k, v in sorted(by_sec.items(), key=lambda kv: -kv[1])))
        emit("  путей с именем пользователя в списке: %d" % len(user_hits))
        if user_hits:
            failures.append("приватность списка тег-площади")
        if a.gaps_out:
            payload = {k: v for k, v in g.items() if k != "список без тегов"}
            payload["список без тегов (маскированный)"] = [mask_rel(p) for p in g["список без тегов"]]
            payload["правило выборки"] = ("путь записи data.js отсутствует среди непустых значений "
                                          "article-tags.json[\"tags\"]")
            blob = (json.dumps(payload, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
            outp = pathlib.Path(a.gaps_out)
            outp.parent.mkdir(parents=True, exist_ok=True)
            outp.write_bytes(blob)
            back = outp.read_bytes()
            emit("  json записан: %s | %d Б | CR=%d | sha256=%s | паритет: %s"
                 % (outp, len(back), back.count(b"\r"), hashlib.sha256(back).hexdigest()[:12],
                    back == blob))
            if back != blob:
                failures.append("запись json тег-площади")

emit("\nитог: %s" % ("ВСЕ ГЕЙТЫ ЗЕЛЁНЫЕ" if not failures else "КРАСНЫЕ: " + ", ".join(failures)))
text = "\n".join(lines) + "\n"
if a.out:
    p = pathlib.Path(a.out)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text.encode("utf-8"))
    b = p.read_bytes()
    print("\nлог записан: %s | %d Б | CR=%d | sha256=%s"
          % (p, len(b), b.count(b"\r"), hashlib.sha256(b).hexdigest()[:12]))
    same = b.decode("utf-8") == text
    print("паритет записанного == напечатанному:", same)
    if not same:
        failures.append("запись лога")
raise SystemExit(1 if failures else 0)
