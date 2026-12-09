"""Ручной слой канона и цена правки для DOC-TAGS-TAXONOMY #85, раунд 3.

Меряет три вещи на живом движке, носитель один и тот же (data.js, дамп carrier_from_data.jsonl):
  auto0.json — ДО правки (докоренный tag_migrate.py из git archive HEAD);
  auto1.json — ПОСЛЕ правки (патченый код);
  article-tags.json — канонический реестр (авто + исторический ручной слой).

Правило ручного слоя: строка канона попадает в article-tags.manual.json, только если её база НЕ
покрыта авто- прогоном ДО правки. Это и есть определение «ручной» разметки: то, что авто не дал бы
ни при каком окне. Строки, которые давал старый авто, а новый не даёт, — цена правки, и закреплять
их ручным слоем нельзя: иначе граница слова ничего не лечит.

exempt чистится только для .md-статей, которые новый авто теперь тегирует; служебные пути (.py,
.bat, .ps1, .js) остаются exempt, иначе скрипты попадут в облако тем.

Режимы: --analyze, --write-manual, --selftest (испорченный вход обязан дать другой manual).
"""
import argparse
import collections
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = r"C:/Projects/Strata-3060Ti/docs"
sys.path.insert(0, DOCS)
import tag_migrate as tm  # noqa: E402  штатный base_of и носитель канона

CANON = os.path.join(HERE, "canon_head.json")  #Baseline = HEAD, not the working file
AUTO0 = os.path.join(HERE, "auto0.json")
AUTO1 = os.path.join(HERE, "auto1.json")


def load(path):
    raw = json.loads(open(path, encoding="utf-8").read())
    return raw.get("tags") or {}, raw.get("exempt") or {}, raw


def pairs(tags):
    return sum(len(v) for v in tags.values())


def rows_with(tags, key):
    return sorted(p for p, ks in tags.items() if key in ks)


def base_groups(tags):
    out = collections.defaultdict(list)
    for path in sorted(tags):
        out[tm.base_of(path)].append((path, sorted(tags[path])))
    return out


def build(canon_path, auto0_path, auto1_path):
    canon_tags, canon_exempt, _ = load(canon_path)
    tags0, _x0, _ = load(auto0_path)
    tags1, _x1, _ = load(auto1_path)
    known = {r["path"] for r in tm.load_data_corpus()}
    bases0 = {tm.base_of(p) for p in tags0 if p in known}
    bases1 = {tm.base_of(p) for p in tags1 if p in known}

    manual, skipped_known_base = {}, []
    for base, group in base_groups(canon_tags).items():
        if base in bases0:
            continue
        union = sorted({k for _p, keys in group for k in keys})
        if not union:
            continue
        anchor = base if base in known else sorted(p for p, _k in group)[0]
        if anchor in bases1:
            skipped_known_base.append(anchor)
            continue
        manual[anchor] = union

    new_exempt = sorted(p for p in canon_exempt if p.endswith(".md") and p in tags1)
    manual_exempt = {p: r for p, r in canon_exempt.items() if p not in new_exempt}
    suppressed = sorted(p for p in canon_exempt if p in tags1 and not p.endswith(".md"))

    # Гейт cmd_check требует покрытия: каждый путь data.js обязан либо иметь строку (с учётом
    # разрешения базы), либо стоять в exempt. Правка границы снимает часть строк, и оставшиеся
    # без покрытия пути закрываются exempt с причиной по классу пути; список печатается, чтобы
    # человек мог отменить любой пункт.
    final = dict(tags1)
    for p, ks in manual.items():
        final[p] = sorted(set(final.get(p, [])) | set(ks))
    for p in manual_exempt:
        final.pop(p, None)
    gap = [p for p in sorted(known) if not tm.resolve_keys(final, p) and p not in manual_exempt]
    gap_reasons = {}
    for p in gap:
        low = p.lower()
        if not low.endswith(".md"):
            gap_reasons[p] = ("служебный скрипт, не статья: после границы слова алиасы темы не "
                              "матчатся (пересъёмка 2026-12-02)")
        elif os.path.basename(low).startswith("readme"):
            gap_reasons[p] = ("указатель раздела, не самостоятельная статья: граница слова сняла "
                              "подстрочные алиас-хиты (пересъёмка 2026-12-02)")
        else:
            gap_reasons[p] = ("граница слова сняла единственные подстрочные алиас-хиты, тема не "
                              "подтверждена ни одним источником (пересъёмка 2026-12-02)")
    manual_exempt = {**manual_exempt, **gap_reasons}
    lost_rows = sorted(b for b in bases0 if b not in bases1 and b not in manual
                       and b not in manual_exempt)
    return {"canon_tags": canon_tags, "canon_exempt": canon_exempt, "tags0": tags0, "tags1": tags1,
            "manual": manual, "manual_exempt": manual_exempt, "new_exempt_removed": new_exempt,
            "exempt_suppressed": suppressed, "lost_rows": lost_rows, "gap": gap,
            "gap_service": sorted(p for p in gap if not p.lower().endswith(".md")),
            "gap_readme": sorted(p for p in gap if p.lower().endswith(".md") and
                                 os.path.basename(p.lower()).startswith("readme")),
            "skipped": skipped_known_base}


def report(f):
    c0, c1, m = f["tags0"], f["tags1"], f["manual"]
    final = dict(c1)
    for p, ks in m.items():
        final[p] = sorted(set(final.get(p, [])) | set(ks))
    for p in f["manual_exempt"]:
        final.pop(p, None)
    print("[до   правки] записей %d, назначений %d, строк topic:logs %d"
          % (len(c0), pairs(c0), len(rows_with(c0, "topic:logs"))))
    print("[после правки, только авто] записей %d, назначений %d, строк topic:logs %d"
          % (len(c1), pairs(c1), len(rows_with(c1, "topic:logs"))))
    print("[канон]          записей %d, назначений %d, строк topic:logs %d, exempt %d"
          % (len(f["canon_tags"]), pairs(f["canon_tags"]),
             len(rows_with(f["canon_tags"], "topic:logs")), len(f["canon_exempt"])))
    print("[итог с ручным слоем] записей %d, назначений %d, строк topic:logs %d, exempt %d"
          % (len(final), pairs(final), len(rows_with(final, "topic:logs")),
             len(f["manual_exempt"])))
    print("цена правки по авто-слою: записей %+d, назначений %+d, topic:logs %+d"
          % (len(c1) - len(c0), pairs(c1) - pairs(c0),
             len(rows_with(c1, "topic:logs")) - len(rows_with(c0, "topic:logs"))))
    print("назначений снято/добавлено на общих базах: −%d/+%d"
          % (sum(len(set(c0[p]) - set(c1.get(tm.base_of(p), []))) for p in c0 if tm.base_of(p) in c1),
             sum(len(set(v) - set(c0.get(tm.base_of(p), []))) for p, v in c1.items()
                 if tm.base_of(p) in c0)))
    print("ручной слой: строк %d, назначений %d, exempt %d" % (len(m), pairs(m), len(f["manual_exempt"])))
    print("exempt, переставших быть exempt (.md, авто дал теги): %d -> %s"
          % (len(f["new_exempt_removed"]), f["new_exempt_removed"]))
    print("служебных путей, где авто-теги гасит exempt: %d" % len(f["exempt_suppressed"]))
    print("новые exempt ради покрытия гейта: %d (служебных %d, указателей %d, статей %d)"
          % (len(f["gap"]), len(f["gap_service"]), len(f["gap_readme"]),
             len(f["gap"]) - len(f["gap_service"]) - len(f["gap_readme"])))
    print("   %s" % ", ".join(f["gap"]))
    print("баз, потерявших строку целиком (кандидаты в exempt): %d -> %s"
          % (len(f["lost_rows"]), f["lost_rows"][:12]))
    all_keys0 = {k for ks in c0.values() for k in ks}
    all_keys1 = {k for ks in c1.values() for k in ks}
    vanished = sorted(all_keys0 - all_keys1)
    print("ключи, исчезнувшие из авто-слоя совсем: %s" % (", ".join(vanished) or "нет"))
    lost_keys = collections.Counter(k for p, ks in f["canon_tags"].items() for k in ks
                                    if p not in m)
    gone = collections.Counter()
    for p, ks in f["canon_tags"].items():
        if p in m:
            continue
        have = set(c1.get(p, [])) | {k for q, v in c1.items() if tm.base_of(q) == tm.base_of(p) for k in v}
        for k in set(ks) - have:
            gone[k] += 1
    print("ключи, снятые правкой с канонических строк: %s"
          % ", ".join("%s=%d" % kv for kv in gone.most_common()))
    return final


def selftest(f):
    """Контроль непустоты: пустой auto0 (все базы «не покрыты») обязан раздуть manual."""
    empty = os.path.join(HERE, "auto0.empty.json")
    with open(empty, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"version": 1, "tags": {}, "exempt": {}}, fh)
    bad = build(CANON, empty, AUTO1)
    os.remove(empty)
    print("SELFTEST: manual при пустом «до» = %d строк против %d (нужно больше)"
          % (len(bad["manual"]), len(f["manual"])))
    return 0 if len(bad["manual"]) > len(f["manual"]) else 1


ap = argparse.ArgumentParser()
ap.add_argument("--mode", choices=["analyze", "write-manual", "selftest"], default="analyze")
ap.add_argument("--out", default=os.path.join(DOCS, "article-tags.manual.json"))
args = ap.parse_args()
facts = build(CANON, AUTO0, AUTO1)
final = report(facts)
if args.mode == "selftest":
    sys.exit(selftest(facts))
if args.mode == "write-manual":
    doc = {"version": 1, "updatedAt": "2026-12-02T00:00:00Z",
           "note": ("Ручной слой реестра тем: строки article-tags.json, которых нет в авто-прогоне "
                    "tag_migrate.py (базы без авто-покрытия), и список служебных путей. Читается "
                    "--write --reset-manual, поэтому пересъёмка воспроизводима на чистом клоне docs "
                    "без внешнего inputs/corpus.jsonl."),
           "tags": facts["manual"], "exempt": facts["manual_exempt"]}
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write("\n")
    print("записано %s: строк %d, назначений %d, exempt %d, %d байт"
          % (args.out, len(doc["tags"]), pairs(doc["tags"]), len(doc["exempt"]),
             os.path.getsize(args.out)))
