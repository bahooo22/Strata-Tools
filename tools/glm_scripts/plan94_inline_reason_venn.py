# -*- coding: utf-8 -*-
"""#94 W0: пересечение причин `inline: false` для рукописных статей.

Снимает две unverifiable-оговорки плана:
1) «оставшиеся ~40 рукописных (из 52 вычтены 9 маркерных и 3 больших,
   пересечение множеств не проверялось)»;
2) знаменатель бокового бандла W0 = сколько рукописных вообще возможно открыть,
   не трогая приватную площадь.

Мера импортирует ЖИВЫЕ модули витрины и повторяет предикат правила
`build_manifest.py:709-715` (`INLINE_MAX`, `AUTO_MARKS`, `has_public_leak`,
`read_text`), а не переписывает его своим портом.

Режимы: --selftest | (прогон) | --json ФАЙЛ
Приватность: имена статей печатаются только как `секция/…-<хэш>`.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import time

DOCS = r"C:/Projects/Strata-3060Ti/docs"
OUT_DIR = (r"E:/eXample/Documents/Source/Github/_work_with_llm/glm"
           r"/2026-12-04_session/log-distill-94/inline-venn")
USER = "eXample"
AUTO_MARK = "<!-- inbox: "
OLD_MARK = "<!-- source: "


def load_live():
    sys.path.insert(0, DOCS)
    import build_manifest as bm
    return bm


def mask_path(rel):
    parts = rel.replace("\\", "/").split("/")
    stem = re.sub(r"\.(md|en\.md)$", "", parts[-1], flags=re.I)
    tail = stem[-6:] if len(stem) >= 6 else stem
    return "/".join(parts[:-1] + ["…" + "-" + tail])


def cells(items):
    """items: список (big, leak, marker) -> словарь ячеек диаграммы Венна."""
    out = {}
    for big, leak, mark in items:
        key = ("big" if big else "") + ("+leak" if leak else "") + ("+mark" if mark else "")
        key = key.strip("+") or "нет причин"
        out[key] = out.get(key, 0) + 1
    return out


def selftest():
    ok = True
    sample = [(True, False, False), (True, True, True), (False, True, False),
              (False, False, True), (False, False, True), (False, True, True),
              (True, False, True), (False, False, False)]
    c = cells(sample)
    t1 = c == {"big": 1, "big+leak+mark": 1, "leak": 1, "mark": 2, "leak+mark": 1,
               "big+mark": 1, "нет причин": 1}
    t2 = sum(c.values()) == len(sample)
    m = mask_path("measurements/2026-11-04-как-нам-быстро-посчитать-dd074a.md")
    t3 = m == "measurements/…-dd074a"
    t4 = not re.search(r"[А-Яа-яЁё]", m) and USER.lower() not in m.lower()
    t5 = AUTO_MARK in "".join(load_live().AUTO_MARKS)
    t6 = bool(re.search(r"/[^\s]*[а-яё]|[а-яё][^\s]*\.(md|py|js|json|ps1|bat)",
                        "measurements/2026-11-04-ты-думаешь-dd074a.md"))
    for name, val in (("К1 ячейки Венна на синтетике", t1), ("К2 сумма ячеек = знаменатель", t2),
                      ("К3 маска оставляет секцию и хвост", t3),
                      ("К4 в маске нет кириллицы и имени пользователя", t4),
                      ("К5 маркер авто-статьы различим в живом AUTO_MARKS", t5),
                      ("К6 негативный контроль: незащищённый путь ловится меркой", t6)):
        print(("OK  " if val else "FAIL") + " " + name)
        ok = ok and val
    print("SELFTEST " + ("OK" if ok else "FAIL"))
    return 0 if ok else 1


def head_sha():
    try:
        r = subprocess.run(["git", "-C", DOCS, "rev-parse", "--short", "HEAD"],
                           capture_output=True, text=True)
        return (r.stdout or "").strip() or "?"
    except Exception:
        return "?"


def main():
    sys.stdout.reconfigure(newline="\n", encoding="utf-8")
    LINES = []

    def say(*a):
        line = " ".join(str(x) for x in a)
        LINES.append(line)
        print(line)

    bm = load_live()
    data = bm.read_data("STRATA_DOCS")
    if data is None:
        print("STRATA_DOCS не читается из data.js")
        return 4
    inbox = bm.read_data("STRATA_INBOX", os.path.join(DOCS, "inbox-index.js")) or []
    adopted = set()
    for rec in inbox:
        ap = rec.get("adopted_path")
        if isinstance(ap, str) and ap:
            adopted.add(ap.replace("\\", "/"))
        dst = rec.get("dest")
        if isinstance(dst, list):
            adopted.update(x.replace("\\", "/") for x in dst if isinstance(x, str))

    rows = []
    rule_mismatch = []
    skipped = []
    for rec in data:
        rel = (rec.get("path") or "").replace("\\", "/")
        if not rel:
            continue
        p = os.path.abspath(os.path.join(DOCS, rel))
        if not os.path.isfile(p):
            skipped.append(rel)
            continue
        text, raw = bm.read_text(p)
        if text is None:
            skipped.append(rel)
            continue
        big = len(raw) > bm.INLINE_MAX
        leak = bool(bm.split_chat_export.has_public_leak(text))
        marker = any(mk in text[:1200] for mk in bm.AUTO_MARKS)
        expected_inline = (not big) and (not leak) and (not marker)
        if bool(rec.get("inline")) != expected_inline:
            rule_mismatch.append({"path": mask_path(rel), "catalog": bool(rec.get("inline")),
                                  "recomputed": expected_inline, "big": big, "leak": leak,
                                  "marker": marker})
        rows.append({"path": rel, "inline": bool(rec.get("inline")), "bytes": len(raw),
                     "big": big, "leak": leak, "marker": marker,
                     "inbox_mark": AUTO_MARK in text[:1200],
                     "old_mark": OLD_MARK in text[:1200],
                     "in_adopted": rel in adopted,
                     "section_field": rec.get("section") or "(пусто)",
                     "section": rel.split("/")[0] if "/" in rel else "(корень)"})

    blocked = [r for r in rows if not r["inline"]]
    auto = [r for r in blocked if r["in_adopted"]]
    hand = [r for r in blocked if not r["in_adopted"]]
    auto_mark = [r for r in blocked if r["marker"] and not r["in_adopted"]]
    hand_cells = cells([(r["big"], r["leak"], r["marker"]) for r in hand])
    auto_cells = cells([(r["big"], r["leak"], r["marker"]) for r in auto])
    hand_bundle = [r for r in hand if not r["leak"] and not r["big"]]
    auto_bundle = [r for r in auto if not r["leak"] and not r["big"]]
    by_section = {}
    by_section_field = {}
    for r in hand:
        by_section[r["section"]] = by_section.get(r["section"], 0) + 1
        by_section_field[r["section_field"]] = by_section_field.get(r["section_field"], 0) + 1
    big_rows = [r for r in hand if r["big"]]
    res = {
        "capturedAt": time.strftime("%Y-%m-%dT%H:%M:%S+03:00"),
        "docsHead": head_sha(),
        "dataJsBytes": os.path.getsize(bm.DATA),
        "dataJsSha256": hashlib.sha256(open(bm.DATA, "rb").read()).hexdigest()[:12],
        "INLINE_MAX": bm.INLINE_MAX,
        "AUTO_MARKS": list(bm.AUTO_MARKS),
        "catalog": {"entries": len(data), "inline_true": sum(1 for r in rows if r["inline"]),
                    "inline_false": len(blocked), "files_missing": len(skipped)},
        "adopted_sidecar": {"records": len(inbox), "paths": len(adopted)},
        "rule_mismatch": len(rule_mismatch),
        "rule_mismatch_rows": rule_mismatch[:12],
        "split": {"blocked_total": len(blocked), "auto": len(auto), "handwritten": len(hand),
                  "handwritten_by_section": dict(sorted(by_section.items(), key=lambda kv: -kv[1])),
                  "handwritten_by_section_field": dict(
                      sorted(by_section_field.items(), key=lambda kv: -kv[1]))},
        "auto_cells": auto_cells,
        "hand_cells": hand_cells,
        "hand_venn": {
            "marker": sum(1 for r in hand if r["marker"]),
            "big": sum(1 for r in hand if r["big"]),
            "leak": sum(1 for r in hand if r["leak"]),
            "marker_and_big": sum(1 for r in hand if r["marker"] and r["big"]),
            "marker_and_leak": sum(1 for r in hand if r["marker"] and r["leak"]),
            "big_and_leak": sum(1 for r in hand if r["big"] and r["leak"]),
            "marker_only": sum(1 for r in hand if r["marker"] and not r["big"] and not r["leak"]),
            "big_only": sum(1 for r in hand if r["big"] and not r["marker"] and not r["leak"]),
            "leak_only": sum(1 for r in hand if r["leak"] and not r["marker"] and not r["big"]),
            "no_reason": sum(1 for r in hand if not (r["big"] or r["leak"] or r["marker"])),
        },
        "bundle": {
            "auto_bytes": sum(r["bytes"] for r in auto),
            "auto_leak": sum(1 for r in auto if r["leak"]),
            "auto_big": sum(1 for r in auto if r["big"]),
            "auto_openable": len(auto_bundle),
            "auto_openable_bytes": sum(r["bytes"] for r in auto_bundle),
            "hand_openable": len(hand_bundle),
            "hand_openable_bytes": sum(r["bytes"] for r in hand_bundle),
            "total_openable": len(auto_bundle) + len(hand_bundle),
            "total_openable_bytes": sum(r["bytes"] for r in auto_bundle)
                                    + sum(r["bytes"] for r in hand_bundle),
            "private_held": sum(1 for r in hand if r["leak"]) + sum(1 for r in auto if r["leak"]),
        },
        "big_rows": [{"path": mask_path(r["path"]), "bytes": r["bytes"],
                      "marker": r["marker"], "leak": r["leak"]} for r in big_rows],
    }
    os.makedirs(OUT_DIR, exist_ok=True)
    jpath = os.path.join(OUT_DIR, "inline-venn.json")
    with open(jpath, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")

    say("СНИМОК: docs HEAD %s | data.js %d Б | sha256 %s | INLINE_MAX %d"
        % (res["docsHead"], res["dataJsBytes"], res["dataJsSha256"], res["INLINE_MAX"]))
    cat = res["catalog"]
    say("КАТАЛОГ: записей %d | inline true %d | inline false %d | файлов нет на диске %d"
        % (cat["entries"], cat["inline_true"], cat["inline_false"], cat["files_missing"]))
    say("САЙДЕКАР: записей %d | путей adopted/dest %d"
        % (res["adopted_sidecar"]["records"], res["adopted_sidecar"]["paths"]))
    say("ВОСПРОИЗВЕДЕНИЕ ПРАВИЛА :709-715: расхождений с каталогом %d" % res["rule_mismatch"])
    for row in res["rule_mismatch_rows"]:
        say("  РАСХОЖДЕНИЕ %s каталог inline=%s пересчёт=%s big=%s leak=%s marker=%s"
            % (row["path"], row["catalog"], row["recomputed"], row["big"], row["leak"],
               row["marker"]))
    sp = res["split"]
    say("РАСЩЕПЛЕНИЕ %d: авто %d | рукописных %d | секции по пути %s | секции по полю каталога %s"
        % (sp["blocked_total"], sp["auto"], sp["handwritten"],
           json.dumps(sp["handwritten_by_section"], ensure_ascii=False),
           json.dumps(sp["handwritten_by_section_field"], ensure_ascii=False)))
    v = res["hand_venn"]
    say("РУКОПИСНЫЕ ВЕНН: маркер %d | больше лимита %d | утечка %d"
        % (v["marker"], v["big"], v["leak"]))
    say("  пересечения: маркер∩большой %d | маркер∩утечка %d | большой∩утечка %d"
        % (v["marker_and_big"], v["marker_and_leak"], v["big_and_leak"]))
    say("  одиночные: только маркер %d | только размер %d | только утечка %d | без причины %d"
        % (v["marker_only"], v["big_only"], v["leak_only"], v["no_reason"]))
    say("  ячейки: %s" % json.dumps(res["hand_cells"], ensure_ascii=False, sort_keys=True))
    say("  авто-ячейки: %s" % json.dumps(res["auto_cells"], ensure_ascii=False, sort_keys=True))
    b = res["bundle"]
    say("БАНДЛ W0: авто %d (%d Б) | рукописных %d (%d Б) | всего %d (%d Б) | больших авто %d"
        % (b["auto_openable"], b["auto_openable_bytes"], b["hand_openable"],
           b["hand_openable_bytes"], b["total_openable"], b["total_openable_bytes"], b["auto_big"]))
    say("ДЕРЖИТ УТЕЧКА: авто %d | рукописных %d | всего %d"
        % (b["auto_leak"], v["leak"], b["private_held"]))
    say("БОЛЬШИЕ РУКОПИСНЫЕ: %s" % json.dumps(res["big_rows"], ensure_ascii=False))

    canars = [
        ("К1 каталожный знаменатель 466 воспроизведён", cat["inline_false"] == 466),
        ("К2 расщепление 414 + 52 = 466",
         sp["auto"] == 414 and sp["handwritten"] == 52 and sp["auto"] + sp["handwritten"]
         == sp["blocked_total"]),
        ("К3 правило :709-715 воспроизводит флаг каталога (расхождений 0)", res["rule_mismatch"] == 0),
        ("К4 сумма ячеек рукописных = 52", sum(res["hand_cells"].values()) == 52),
        ("К5 большие рукописных = 3 на 2 077 664 Б",
         v["big"] == 3 and sum(x["bytes"] for x in res["big_rows"]) == 2077664),
        ("К6 утечка среди авто = 4", b["auto_leak"] == 4),
        ("К7 в печати нет имени пользователя", USER.lower() not in "\n".join(LINES).lower()),
        ("К8 в печати нет кирилличных имён файлов (маска работает)",
         not [ln for ln in LINES
              if re.search(r"/[^\s]*[а-яё]|[а-яё][^\s]*\.(md|py|js|json|ps1|bat)", ln)]),
        ("К9 обе разбивки секций дают сумму 52",
         sum(sp["handwritten_by_section"].values()) == 52
         and sum(sp["handwritten_by_section_field"].values()) == 52),
    ]
    fails = 0
    for name, val in canars:
        say(("OK   " if val else "FAIL ") + name)
        fails += 0 if val else 1
    say("ИТОГ КАНАРЕЕК: фейлов %d" % fails)
    say("НОСИТЕЛЬ: %s" % jpath)
    opath = os.path.join(OUT_DIR, "inline-venn.out")
    with open(opath, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(LINES) + "\n")
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    sys.exit(main())
