"""Сверка двух знаменателей по живым абсолютным путям (04.12, #94, п. 5 / п. 10 / R5 / W4).

План держал две несопоставленные цифры: сборка `--check-links` печатает «file:/// или
абсолютных 15», а текстовая съёмка п. 10 - «191 вхождение `](file:///`, из них 20 с живым
путём в 7 файлах». Носитель не переписывает меру, а импортирует регулярные выражения,
`SKIP_DIRS` и функцию проверки из живых `docs/build_manifest.py` и `docs/split_chat_export.py`,
поэтому классы считаются предикатами витрины, а не моей трактовкой.

От первой же сверки вскрылся класс, о котором план молчал: санитайжер съедает закрывающую
скобку ссылки, и `scrub_paths` превращает `[README](file:///X:/…/a.md)` в
`[README](file:///[путь]`. Для парсера ссылки это перестает быть ссылкой, поэтому сборка её
не считает, а читатель видит обломок разметки. Канарейка C1 фиксирует это как свойство
сегодняшнего кода: если `RE_PRIVATE_PATH` починят, C1 станет красной и съёмку придётся переснять.

Наружу не печатается ни одного приватного пути: цель показывается хвостом из двух сегментов
после маски, имя пользователя заменяется.
"""

import io
import os
import re
import sys
import json
import contextlib
import argparse
import hashlib
import pathlib
import collections

DOCS = r"C:/Projects/Strata-3060Ti/docs"
MARKER = "file:///"
USER = "eXample"
PLACEHOLDER = "[путь]"


def load_store():
    """Импорт живых модулей: те же regex, тот же обход, та же санация."""
    sys.path.insert(0, DOCS)
    import build_manifest as bm
    import split_chat_export as sc
    return bm, sc


def mask(target):
    """Приватная форма цели: без имени пользователя и без домашней части."""
    t = target.replace(USER, "<user>")
    parts = [x for x in re.split(r"[/\\\\]", re.sub(r"^file://[\\/]*", "", t)) if x]
    return "/".join(parts[-2:]) if len(parts) > 2 else (parts[-1] if parts else t)


def canonical_count(bm):
    """Число и позиции, которые считает сама сборка (её предикат, не мой)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = bm.check_links(bm.DOCS, corpus=True)
    hits = [m.group(1, 2) for m in
            re.finditer(r"^ЦЕЛЬ-ПУТЬ: (\S+) -> (.*)$", buf.getvalue(), re.M)]
    summary = [l for l in buf.getvalue().splitlines() if l.startswith("цели ссылок")]
    return rc, hits, (summary[0] if summary else "")


def catalog_flags(bm):
    """path -> inline из собранного data.js: виден ли обломок читателю сегодня.

    Записи генерируются сборкой в одну строку на поле, поэтому флаг сопоставляется с
    ближайшим предыдущим `path`; если сопоставились не все записи - канарейка краснеет,
    и класс «виден сегодня» считается недоказанным.
    """
    raw = open(os.path.join(bm.DOCS, "data.js"), encoding="utf-8", errors="replace").read()
    flags, last = {}, None
    for m in re.finditer(r'"(path|inline)":\s*("(?:[^"\\]|\\.)*"|true|false)', raw):
        if m.group(1) == "path":
            last = json.loads(m.group(2)).replace("\\", "/")
        elif last is not None:
            flags[last] = (m.group(2) == "true")
    return flags


def classes(bm, flags):
    """Разложение по классам на том же множестве файлов, что обходит сборка."""
    rx_literal = re.compile(r"\]\(" + re.escape(MARKER) + r"([^)\s]*)")
    rows = []
    for dp, dn, fn in os.walk(bm.DOCS):
        dn[:] = [d for d in dn if d not in bm.SKIP_DIRS and d not in (".git", "node_modules")]
        for f in fn:
            if not f.lower().endswith(".md"):
                continue
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, bm.DOCS).replace(os.sep, "/")
            text = open(p, encoding="utf-8", errors="replace").read()
            lit = [m.group(1) for m in rx_literal.finditer(text)]
            # A3: плейсхолдеры, у которых закрывающая скобка всё же уцелела (шаблон
            # RE_PRIVATE_PATH останавливается на пробеле, поэтому съедает её не всегда).
            ph_paren = sum(1 for m in rx_literal.finditer(text)
                           if PLACEHOLDER in m.group(1)
                           and m.end() < len(text) and text[m.end()] == ")")
            store_targets = [m.group(1) for m in bm.RE_MD_LINK.finditer(text)]
            store_targets += [m.group(1) for m in bm.RE_MD_IMG.finditer(text)]
            clickable = [t for t in store_targets
                         if (t.startswith("file:") or re.match(r"^[A-Za-z]:", t)
                             or t.startswith("/")) and PLACEHOLDER not in t]
            rows.append({
                "path": rel,
                "section": rel.split("/")[0] if "/" in rel else ".",
                "in_catalog": rel in flags,
                "inline": flags.get(rel),
                "auto": any(m in text[:1200] for m in bm.AUTO_MARKS),
                "marker": text.count(MARKER),
                "literal_after_bracket": len(lit),
                "literal_placeholder": sum(1 for x in lit if PLACEHOLDER in x),
                "literal_placeholder_paren": ph_paren,
                "literal_live": sum(1 for x in lit if PLACEHOLDER not in x),
                "clickable_live": len(clickable),
                "clickable_live_masked": [mask(x) for x in clickable],
                "bare_marker": max(text.count(MARKER) - len(lit), 0),
                "user_ci": len(re.findall(USER, text, re.I)),
            })
    return rows


def repro(bm, sc):
    """Контролируемая репродукция: что санация делает с целой ссылкой."""
    line = "См. [README](file:///E:/Example/Documents/a.md) и [Otdchet](file:///C:/Projects/x/b.md)."
    out = sc.scrub_paths(line)
    return {
        "input_links": len(bm.RE_MD_LINK.findall(line)),
        "output_links": len(bm.RE_MD_LINK.findall(out)),
        "output_has_bracket_paren": "](" in out,
        "closing_parens_before": line.count(")"),
        "closing_parens_after": out.count(")"),
    }


def visibility(rows):
    """Где обломки видны сегодня: тело статьи в каталоге или спрятано до W0."""
    out = {"inline_true": 0, "inline_false": 0, "unmapped": 0,
           "files_inline_true": 0, "files_inline_false": 0}
    for x in rows:
        if not x["literal_placeholder"]:
            continue
        if x["inline"] is True:
            out["inline_true"] += x["literal_placeholder"]
            out["files_inline_true"] += 1
        elif x["inline"] is False:
            out["inline_false"] += x["literal_placeholder"]
            out["files_inline_false"] += 1
        else:
            out["unmapped"] += x["literal_placeholder"]
    return out


def canaries(bm, rows, hits, r, vis):
    live = sum(x["clickable_live"] for x in rows)
    lit = sum(x["literal_after_bracket"] for x in rows)
    ph = sum(x["literal_placeholder"] for x in rows)
    lit_live = sum(x["literal_live"] for x in rows)
    files = {h[0] for h in hits}
    my_live_files = {x["path"] for x in rows if x["clickable_live"]}
    return [
        ("regexes and SKIP_DIRS imported from live modules",
         bool(bm.RE_MD_LINK.pattern) and "inbox" in bm.SKIP_DIRS),
        ("C2 сумма классов сходится: литерал = плейсхолдер + живой",
         lit == ph + lit_live),
        ("C3 кликабельных целей == позиции, засчитанные сборкой (%d)" % live,
         live == len(hits) and my_live_files == files),
        ("C4 плейсхолдер-литералов больше нуля (иначе фильтр :1026 ни при чём)", ph > 0),
        ("C1 санация ломает закрывающую скобку ссылки (свойство сегодняшнего кода)",
         r["input_links"] == 2 and r["output_links"] == 0 and r["closing_parens_after"]
         < r["closing_parens_before"]),
        ("C5 каждый плейсхолдер сопоставлен с записью каталога (unmapped=0)",
         vis["unmapped"] == 0),
        ("нет приватного имени в печати", not any(
            USER in t for x in rows for t in x["clickable_live_masked"])),
    ]


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    args = ap.parse_args(argv[1:])
    try:
        sys.stdout.reconfigure(newline="\n", encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    bm, sc = load_store()

    rc, hits, summary_line = canonical_count(bm)
    flags = catalog_flags(bm)
    rows = classes(bm, flags)
    r = repro(bm, sc)
    vis = visibility(rows)
    checks = canaries(bm, rows, hits, r, vis)

    def tot(k):
        return sum(x[k] for x in rows)

    def nf(k):
        return len([x for x in rows if x[k]])

    print("СБОРКА (её собственный предикат): rc=%d | %s" % (rc, summary_line))
    print("  позиций ЦЕЛЬ-ПУТЬ: %d в %d файле(ах)" % (len(hits), len({h[0] for h in hits})))
    print("КЛАССЫ НА МНОЖЕСТВЕ ФАЙЛОВ СБОРКИ (md вне %s):" % ", ".join(sorted(bm.SKIP_DIRS)))
    print("  всего файлов            : %d" % len(rows))
    print("  A литерал '](file:///'  : %d в %d файле(ах)" % (tot("literal_after_bracket"),
                                                             nf("literal_after_bracket")))
    print("  A1 из них плейсхолдер   : %d в %d файле(ах)" % (tot("literal_placeholder"),
                                                             nf("literal_placeholder")))
    print("  A3 из них сохранили ')' : %d в %d файле(ах)  -> потеряны: %d"
          % (tot("literal_placeholder_paren"), nf("literal_placeholder_paren"),
             tot("literal_placeholder") - tot("literal_placeholder_paren")))
    print("  A2 из них живой путь    : %d в %d файле(ах)" % (tot("literal_live"),
                                                             nf("literal_live")))
    print("  B кликабельных целей    : %d в %d файле(ах)  <- это и считает сборка"
          % (tot("clickable_live"), nf("clickable_live")))
    print("  C маркеров вне '](...)': %d в %d файле(ах)" % (tot("bare_marker"), nf("bare_marker")))
    print("  D имя пользователя     : %d (без учёта регистра) в %d файле(ах)"
          % (tot("user_ci"), nf("user_ci")))
    print("  всего вхождений 'file:///': %d" % tot("marker"))
    print("  флаг inline в data.js: записей %d | true %d | false %d"
          % (len(flags), sum(1 for v in flags.values() if v),
             sum(1 for v in flags.values() if v is False)))
    print("РЕПРОДУКЦИЯ САНЦИИ (синтетика, control):")
    print("  ссылок на входе %d -> на выходе %d ; закрывающих скобок %d -> %d"
          % (r["input_links"], r["output_links"], r["closing_parens_before"],
             r["closing_parens_after"]))
    print("  вывод: плейсхолдер съедает ')' и хвост предложения, ссылка перестаёт быть ссылкой")
    print("ВИДИМОСТЬ ОБЛОМКОВ (плейсхолдер-позиции по флагу inline):")
    print("  тело в каталоге (inline true, видно сегодня) : %d в %d файле(ах)"
          % (vis["inline_true"], vis["files_inline_true"]))
    print("  тело спрятано  (inline false, всплывёт на W0): %d в %d файле(ах)"
          % (vis["inline_false"], vis["files_inline_false"]))
    print("  без записи в каталоге                        : %d" % vis["unmapped"])
    print("ФАЙЛЫ С КЛИКАБЕЛЬНЫМИ ЖИВЫМИ ЦЕЛЯМИ:")
    for x in [y for y in rows if y["clickable_live"]]:
        print("  %-56s %d : %s" % (x["path"], x["clickable_live"],
                                   ", ".join(x["clickable_live_masked"][:3])))
    print("ФАЙЛЫ С БОЛЬШЕГОО ЧИСЛОМ ПЛЕЙСХОЛДЕР-ЛИТЕРАЛОВ (имя маскировано:")
    print("  авто-заголовок статьи = дословный фрагмент реплики человека, п. 5 плана):")
    for x in sorted((y for y in rows if y["literal_placeholder"]),
                    key=lambda y: -y["literal_placeholder"])[:6]:
        sect, _, tail = x["path"].partition("/")
        print("  %-24s …-%s  %d" % (sect, tail.rsplit("-", 1)[-1].rsplit(".", 1)[0],
                                    x["literal_placeholder"]))
    print("КАНАРЕЙКИ:")
    for name, ok in checks:
        print("  %-64s %s" % (name, ok))
    print("ВЫВОД: '20 живых путей в 7 файлах' меркой не воспроизводится. Факт: %d литералов "
          "`](file:///`, из них %d уже плейсхолдеры (битая разметка, не приватная площадь), "
          "%d живых и кликабельных в %d файле(ах) плюс %d маркеров вне ссылочной формы в "
          "%d файле(ах)."
          % (tot("literal_after_bracket"), tot("literal_placeholder"), tot("literal_live"),
             nf("clickable_live"), tot("bare_marker"), nf("bare_marker")))

    ok_all = all(v for _, v in checks)

    def shown(x):
        # имя авто-статьи = дословный фрагмент реплики человека (п. 5 плана),
        # поэтому в носитель идёт секция и хвост-отпечаток
        if not x["auto"]:
            return x["path"]
        sect, _, tail = x["path"].partition("/")
        return "%s/…-%s" % (sect, tail.rsplit("-", 1)[-1].split(".")[0])

    if args.json:
        payload = {
            "store": {"rc": rc, "summary": summary_line, "counted_positions": len(hits),
                      "counted_files": sorted({h[0] for h in hits})},
            "classes": {
                "md_files_walked": len(rows),
                "literal_after_bracket": tot("literal_after_bracket"),
                "literal_placeholder": tot("literal_placeholder"),
                "literal_placeholder_paren": tot("literal_placeholder_paren"),
                "literal_placeholder_files": nf("literal_placeholder"),
                "literal_live": tot("literal_live"),
                "clickable_live_targets": tot("clickable_live"),
                "clickable_live_files": sorted(shown(x) for x in rows if x["clickable_live"]),
                "bare_marker_occurrences": tot("bare_marker"),
                "bare_marker_files": sorted(shown(x) for x in rows if x["bare_marker"]),
                "user_ci_occurrences": tot("user_ci"),
                "user_ci_files": nf("user_ci"),
                "marker_total": tot("marker"),
                "SKIP_DIRS": sorted(bm.SKIP_DIRS),
            },
            "placeholder_files": [{"path": x["path"], "count": x["literal_placeholder"],
                                   "paren_kept": x["literal_placeholder_paren"],
                                   "inline": x["inline"], "auto": x["auto"]}
                                  for x in sorted(rows, key=lambda y: -y["literal_placeholder"])
                                  if x["literal_placeholder"]],
            "visibility": vis,
            "catalog_inline_counts": {"entries": len(flags),
                                      "true": sum(1 for v in flags.values() if v),
                                      "false": sum(1 for v in flags.values() if v is False)},
            "scrub_repro": r,
            "canaries": [{"name": n, "ok": bool(v)} for n, v in checks],
        }
        path = pathlib.Path(args.json)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False, indent=1) + "\n")
        print("JSON: %s %d байт sha256 %s"
              % (path, path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest()[:12]))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
