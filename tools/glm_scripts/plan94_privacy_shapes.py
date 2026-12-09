"""Счётчик вхождений приватных маркеров в публикуемом корпусе docs с разбивкой по формам.

Знаменатель: файлы `.md` в дереве docs. Маркеры берутся из среды (имя пользователя и
домашний префикс не печатаются в этом файле и не попадают в носители).

Классификация вхождения имени:
  inside  - позиция лежит внутри совпадения канонического RE_PRIVATE_PATH (файл просто
            не проходил scrub_paths);
  outside - позиция вне любого такого совпадения (форма, которую шаблон не видит:
            unix-префикс /<литера>/<user>/ и HOST\\<user>).

Режимы: --corpus (обход дерева), --selftest (три формы на синтетике).
"""

import argparse
import os
import re
import sys

DOCS = r"C:/Projects/Strata-3060Ti/docs"
sys.path.insert(0, DOCS)
sys.stdout.reconfigure(encoding="utf-8")

from split_chat_export import RE_PRIVATE_PATH  # noqa: E402

USER = os.environ.get("USERNAME", "")
SKIP_DIRS = {".git", "node_modules", "__pycache__"}
CASE_SENSITIVE = False


def marker_spans(text: str, needle: str):
    if not needle:
        return []
    if CASE_SENSITIVE:
        low, nlow = text, needle
    else:
        low, nlow = text.lower(), needle.lower()
    out, i = [], low.find(nlow)
    while i >= 0:
        out.append((i, i + len(needle)))
        i = low.find(nlow, i + 1)
    return out


def covered(pos, spans):
    return any(a <= pos < b for a, b in spans)


def scan(path, needles):
    raw = open(path, "rb").read().decode("utf-8", "replace")
    priv = [(m.start(), m.end()) for m in RE_PRIVATE_PATH.finditer(raw)]
    res = {}
    for key, needle in needles.items():
        sp = marker_spans(raw, needle)
        inside = sum(1 for a, _b in sp if covered(a, priv))
        res[key] = (len(sp), inside, len(sp) - inside)
    return res, len(raw.encode("utf-8"))


def corpus(by_dir=False):
    needles = {"user": USER, "Users": "Users", "home": os.environ.get("USERPROFILE", "")}
    tot = {k: [0, 0, 0] for k in needles}
    files_hits = {k: 0 for k in needles}
    groups = {}
    nfiles, nbytes = 0, 0
    for dp, dn, fn in os.walk(DOCS):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for name in fn:
            if not name.lower().endswith(".md"):
                continue
            p = os.path.join(dp, name)
            res, size = scan(p, needles)
            nfiles += 1
            nbytes += size
            rel = os.path.relpath(dp, DOCS).replace("\\", "/")
            top = "<корень>" if rel == "." else rel.split("/")[0]
            g = groups.setdefault(top, [0, 0, 0, 0])
            g[0] += 1
            g[1] += res["user"][0]
            g[2] += res["user"][1]
            g[3] += res["user"][2]
            for k, (c, ins, out) in res.items():
                tot[k][0] += c
                tot[k][1] += ins
                tot[k][2] += out
                files_hits[k] += 1 if c else 0
    print(f"файлов .md: {nfiles}  байт: {nbytes}")
    for k in needles:
        c, ins, out = tot[k]
        print(f"{k:>6}: всего {c}  внутри-шаблона {ins}  вне-шаблона {out}  файлов {files_hits[k]}")
    print(f"проверка суммы user: {tot['user'][1]} + {tot['user'][2]} = "
          f"{tot['user'][1] + tot['user'][2]} против {tot['user'][0]}")
    if by_dir:
        print("--- по каталогу верхнего уровня: файлов | user всего | внутри | вне ---")
        for top, (nf, c, ins, out) in sorted(groups.items(), key=lambda kv: -kv[1][1]):
            print(f"{top:16} {nf:5} {c:8} {ins:8} {out:8}")


def classify_form(ctx_before: str, ctx_after: str):
    """Форма вхождения имени по соседнему контексту (только для вне-шаблона)."""
    if re.search(r"/[A-Za-z]/$", ctx_before):
        return "unix-префикс /<литера>/<user>/"
    if ctx_before.endswith("-"):
        return "склейка в имени каталога (E--<user>-...)"
    if ctx_before.endswith(chr(92)) or ctx_before.endswith("/"):
        return "после разделителя без диска (ХОСТ\\<user> и т. п.)"
    if re.match(r"^[A-Za-z]:", ctx_after):
        return "перед двоеточием диска"
    return "прочее (отдельное слово / иное)"


def forms(exclude):
    needles = {"user": USER}
    buckets, files_with_outside = {}, set()
    for dp, dn, fn in os.walk(DOCS):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for name in fn:
            if not name.lower().endswith(".md"):
                continue
            p = os.path.join(dp, name)
            rel = os.path.relpath(p, DOCS).replace(os.sep, "/")
            if any(rel.startswith(x + "/") for x in exclude):
                continue
            raw = open(p, "rb").read().decode("utf-8", "replace")
            priv = [(m.start(), m.end()) for m in RE_PRIVATE_PATH.finditer(raw)]
            for a, b in marker_spans(raw, USER):
                if covered(a, priv):
                    continue
                form = classify_form(raw[max(0, a - 40):a].lower(), raw[b:b + 12].lower())
                buckets[form] = buckets.get(form, 0) + 1
                files_with_outside.add(rel)
    total = sum(buckets.values())
    print(f"исключены: {', '.join(exclude) if exclude else 'нет'}")
    print(f"вне-шаблона вхождений: {total}  файлов с ними: {len(files_with_outside)}")
    for form, cnt in sorted(buckets.items(), key=lambda kv: -kv[1]):
        print(f"{cnt:6}  {form}")


def fresh(since_iso):
    from datetime import datetime, timezone
    cutoff = datetime.fromisoformat(since_iso.replace("Z", "+00:00"))
    rows = []
    n = 0
    for dp, dn, fn in os.walk(DOCS):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for name in fn:
            if not name.lower().endswith(".md"):
                continue
            n += 1
            p = os.path.join(dp, name)
            mt = datetime.fromtimestamp(os.path.getmtime(p), timezone.utc)
            if mt >= cutoff:
                rows.append((mt.isoformat(), os.path.getsize(p),
                             os.path.relpath(p, DOCS).replace(os.sep, "/")))
    print(f"всего .md в дереве: {n}")
    print(f"новее {since_iso}: {len(rows)}")
    for mt, size, rel in sorted(rows):
        print(f"{mt}  {size:9}  {rel}")


def selftest():
    cases = [
        ("drive", rf"C:\{USER}\proj\a.md", True),
        ("unc", rf"\\nas\share\{USER}\a.md", True),
        ("unix", f"/e/{USER}/Documents/a.md", False),
        ("host", f"MYPC\\{USER}\\docs", False),
    ]
    bad = 0
    for name, s, expect in cases:
        priv = [(m.start(), m.end()) for m in RE_PRIVATE_PATH.finditer(s)]
        sp = marker_spans(s, USER)
        got = bool(sp) and covered(sp[0][0], priv)
        flag = "OK" if got == expect else "РАСХОЖДЕНИЕ"
        bad += got != expect
        print(f"{flag:12} | {name:6} | шаблон видит {got} (ожидалось {expect}) | {s}")
    form_cases = [
        (f"/e/{USER}/Documents/a.md", "unix-префикс /<литера>/<user>/"),
        (f"E--{USER}-Documents/a.md", "склейка в имени каталога (E--<user>-...)"),
        (f"MYPC{chr(92)}{USER}{chr(92)}docs", "после разделителя без диска (ХОСТ\\<user> и т. п.)"),
    ]
    for s, expect in form_cases:
        i = s.lower().find(USER.lower())
        j = i + len(USER)
        got = classify_form(s[max(0, i - 40):i].lower(), s[j:j + 12].lower())
        flag = "OK" if got == expect else "РАСХОЖДЕНИЕ"
        bad += got != expect
        print(f"{flag:12} | форма {got} (ожидалось {expect})")
    print("SELFTEST:", "PASS" if bad == 0 else f"FAIL ({bad})")
    return 0 if bad == 0 else 1


def top(n, exclude):
    needles = {"user": USER}
    rows = []
    for dp, dn, fn in os.walk(DOCS):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for name in fn:
            if not name.lower().endswith(".md"):
                continue
            p = os.path.join(dp, name)
            rel = os.path.relpath(p, DOCS).replace(os.sep, "/")
            if any(rel.startswith(x + "/") for x in exclude):
                continue
            res, _size = scan(p, needles)
            c, ins, out = res["user"]
            if c:
                rows.append((c, ins, out, rel))
    rows.sort(key=lambda r: (-r[0], r[3]))
    print(f"исключены: {', '.join(exclude) if exclude else 'нет'}  "
          f"регистр маркера учитываем: {CASE_SENSITIVE}")
    print(f"файлов с маркером: {len(rows)}  всего: {sum(r[0] for r in rows)}  "
          f"внутри: {sum(r[1] for r in rows)}  снаружи: {sum(r[2] for r in rows)}")
    print("--- всего | внутри | снаружи | путь ---")
    for c, ins, out, rel in rows[:n]:
        print(f"{c:6} {ins:6} {out:6}  {rel}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", action="store_true")
    ap.add_argument("--by-dir", action="store_true")
    ap.add_argument("--top", type=int, metavar="N")
    ap.add_argument("--forms", action="store_true")
    ap.add_argument("--case", action="store_true",
                    help="учитывать регистр маркера (уточняет определение прежней съёмки)")
    ap.add_argument("--fresh", metavar="ISO_UTC", help="список .md новее метки (объяснение знаменателя)")
    ap.add_argument("--exclude", default="")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    global CASE_SENSITIVE
    CASE_SENSITIVE = a.case
    if not USER:
        print("USERNAME недоступен — маркер не определён")
        return 2
    if a.selftest:
        return selftest()
    if a.top:
        top(a.top, [x.strip() for x in a.exclude.split(",") if x.strip()])
        return 0
    if a.corpus:
        corpus(by_dir=a.by_dir)
        return 0
    if a.forms:
        forms([x.strip() for x in a.exclude.split(",") if x.strip()])
        return 0
    if a.fresh:
        fresh(a.fresh)
        return 0
    print("укажите --corpus, --top N [--exclude inbox], --forms [--exclude inbox], "
          "--fresh ISO_UTC или --selftest")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
