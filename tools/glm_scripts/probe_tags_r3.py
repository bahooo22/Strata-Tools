"""Зонд раунда 3 по реестру тегов: цена границы слова, цена окна тела, сверка носителей.

Меры строятся на одном корпусе (пин inputs/corpus.jsonl), чтобы «до/после» были сопоставимы.
Подешевле: граница считается только там, где подстрока уже нашлась.

Запуск: python -X utf8 probe_tags_r3.py [--pin PATH]
"""
import argparse
import json
import os
import re
import sys
from collections import defaultdict

sys.stdout.reconfigure(encoding="utf-8")

DOCS = "C:/Projects/Strata-3060Ti/docs"
PIN = "C:/Projects/Strata-3060Ti/_pinDinputs/corpus.jsonl"
CYR = "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"

EDGE_RE = {}


def hit_edge(low, phrase):
    """Граница = слева и справа нет буквы любого письма и нет цифры."""
    ph = phrase.lower()
    rx = EDGE_RE.get(ph)
    if rx is None:
        rx = re.compile(r"(?<![^\W_])" + re.escape(ph) + r"(?![^\W_])")
        EDGE_RE[ph] = rx
    return rx.search(low) is not None


def read_disk(rel):
    full = os.path.normpath(os.path.join(DOCS, rel))
    if not os.path.isfile(full):
        return ""
    text = open(full, encoding="utf-8", errors="replace").read().replace("\r\n", "\n")
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            tail = text[end + 4:]
            nl = tail.find("\n")
            text = tail[nl + 1:] if nl != -1 else ""
    return text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pin", default=PIN)
    args = ap.parse_args()
    sys.path.insert(0, DOCS)
    import tag_migrate as tm

    catalog = tm.load_catalog(os.path.join(DOCS, "tag-catalog.json"))
    corpus = [json.loads(l) for l in open(args.pin, encoding="utf-8") if l.strip()]
    reg = tm.load_registry(os.path.join(DOCS, "article-tags.json"))
    print("записей корпуса: %d; реестр: tags %d, exempt %d" % (
        len(corpus), len(reg["tags"]), len(reg["exempt"])))

    aliases_by_key = {}
    for key, meta in catalog.items():
        al = [a for a in (meta.get("aliases") or []) if a]
        if key not in al:
            al.append(key)
        aliases_by_key[key] = al

    # Полные тела с диска (окно не применено), кэш одного чтения.
    full_body = {}
    for rec in corpus:
        body = rec.get("body") or rec.get("content") or ""
        full_body[rec["path"]] = body if body else read_disk(rec["path"])
    over = {p for p, t in full_body.items() if len(t) > tm.BODY_CHARS}
    print("тел длиннее BODY_CHARS=%d: %d записей" % (tm.BODY_CHARS, len(over)))

    def srcs(rec, windowed):
        out = {}
        for name, val in tm.sources_of(rec, True).items():
            if name == "body" and not windowed:
                val = tm.strip_provenance(full_body.get(rec["path"], ""))
            out[name] = (val or "").lower()
        return out

    def alias_hits(rec, windowed):
        """{алиас: число источников-попаданий} для двух определений матчинга."""
        s = srcs(rec, windowed)
        res = defaultdict(lambda: [0, 0])
        for key, al in aliases_by_key.items():
            for a in al:
                la = a.lower()
                for t in s.values():
                    if la in t:
                        res[a][0] += 1
                        if hit_edge(t, la):
                            res[a][1] += 1
        return res

    for windowed in (True, False):
        tag = "окно 6000 (текущий код)" if windowed else "полное тело (пункт B)"
        sub = edge = 0
        pairs_sub, pairs_edge = set(), set()
        delta = defaultdict(int)
        # Граница считается только там, где подстрока уже нашлась.
        per = {}
        for rec in corpus:
            per[rec["path"]] = alias_hits(rec, windowed)
        for rec in corpus:
            hits = per[rec["path"]]
            seen_aliases = set()
            for key, al in aliases_by_key.items():
                for a in al:
                    if a in seen_aliases:
                        continue
                    seen_aliases.add(a)
                    s, e = hits[a]
                    sub += s
                    edge += e
                    if s != e:
                        delta[a] += s - e
                    if s:
                        pairs_sub.add((rec["path"], key))
                    if e:
                        pairs_edge.add((rec["path"], key))
        print("\n[П1/%s] сражений алиас-×-источник: подстрока %d, граница %d, дельта %d" % (
            tag, sub, edge, sub - edge))
        print("[П1/%s] пар (документ, ключ): подстрока %d, граница %d, дельта %d" % (
            tag, len(pairs_sub), len(pairs_edge), len(pairs_sub) - len(pairs_edge)))
        top = sorted(delta.items(), key=lambda kv: (-kv[1], kv[0]))[:12]
        print("[П1/%s] алиасы с потерей: %d, топ: %s" % (tag, len(delta), top))

    # П1в: конкретно «лог» и строки topic:logs
    for windowed in (True, False):
        s = e = inside = 0
        for rec in corpus:
            for t in srcs(rec, windowed).values():
                n = t.count("лог")
                if n:
                    s += n
                    inside += sum(1 for m in re.finditer("лог", t)
                                  if (m.start() and re.match(r"[\w]", t[m.start() - 1]))
                                  or (m.end() < len(t) and re.match(r"[\w]", t[m.end()])))
                if hit_edge(t, "лог"):
                    e += 1
        tag = "окно" if windowed else "полное"
        print("[П1в/%s] «лог»: источник-попаданий подстрокой %d, по границе %d, внутри слова %d" % (
            tag, s, e, inside))

    logs_rows = sorted(p for p, ks in reg["tags"].items() if "topic:logs" in ks)
    only_sub = []
    for p in logs_rows:
        rec = next((r for r in corpus if r["path"] == p), None)
        if rec is None:
            continue
        s = srcs(rec, False)
        has_edge = any(hit_edge(t, "лог") for t in s.values())
        has_sub = any("лог" in t for t in s.values())
        if has_sub and not has_edge:
            only_sub.append(p)
    print("[П1в] строк topic:logs: %d; держатся только на подстроке (полное тело): %d" % (
        len(logs_rows), len(only_sub)))
    for p in only_sub[:10]:
        print("      ", p)

    # П2: exempt, зависящие от окна
    gain, lost = [], []
    for p in sorted(over):
        rec = next((r for r in corpus if r["path"] == p), None)
        if rec is None:
            continue
        a_win = tm.classify_scored(rec, catalog, True)[0]
        r_full = dict(rec)
        r_full["body"] = full_body[p]
        tm._BODY_CACHE[p] = tm.strip_provenance(full_body[p])
        a_full = tm.classify_scored(r_full, catalog, True)[0]
        if set(a_full) != set(a_win):
            (gain if set(a_full) - set(a_win) else lost).append((p, sorted(a_win), sorted(a_full)))
    print("\n[П2] авто-набор изменился без окна: стало больше %d, стало меньше %d" % (len(gain), len(lost)))
    reg_exempt = set(reg["exempt"])
    for p, a_win, a_full in gain:
        print("   %s%s: %s -> %s" % ("[exempt] " if p in reg_exempt else "        ",
                                     p, a_win, a_full))
    for p, a_win, a_full in lost[:10]:
        print("   [минус] %s: %s -> %s" % (p, a_win, a_full))
    ex_gain = [p for p, _a, _f in gain if p in reg_exempt]
    print("[П2] exempt-пути, переставшие быть exempt на полном теле: %d -> %s" % (len(ex_gain), ex_gain))

    # П3: носители — пин против data.js
    text = open(os.path.join(DOCS, "data.js"), encoding="utf-8").read()
    marker = "window.STRATA_DOCS = "
    ddocs, _ = json.JSONDecoder().raw_decode(text[text.index(marker) + len(marker):])
    bypath = {d["path"]: d for d in ddocs}
    pinpath = {r["path"] for r in corpus}
    print("\n[П3] data.js %d, пин %d, пересечение %d, только в пине %d, только в data %d" % (
        len(bypath), len(pinpath), len(bypath & pinpath), len(pinpath - set(bypath)),
        len(set(bypath) - pinpath)))
    diffs = defaultdict(int)
    for r in corpus:
        d = bypath.get(r["path"])
        if not d:
            continue
        for f in ("title", "summary", "headings", "topics", "section", "kind"):
            if str(r.get(f, "")) != str(d.get(f, "")):
                diffs[f] += 1
        if not (r.get("body") or r.get("content")) and d.get("content"):
            diffs["data_has_body_pin_empty"] += 1
    print("[П3] расхождений поля: %s" % dict(diffs))
    print("[П3] project в data.js: %s" % ("project" in ddocs[0]))
    sec2proj = defaultdict(set)
    for r in corpus:
        sec2proj[r.get("section")].add(r.get("project"))
    print("[П3] section -> проекты: %s" % {k: sorted(v) for k, v in sorted(sec2proj.items())})
    pre2proj = defaultdict(set)
    for r in corpus:
        parts = r["path"].split("/")
        pre2proj[parts[0] if len(parts) > 1 else "(корень docs)"].add(r.get("project"))
    print("[П3] первый сегмент пути -> проекты: %s" % {k: sorted(v) for k, v in sorted(pre2proj.items())})
    allow = {k: meta.get("projects") for k, meta in catalog.items() if meta.get("projects")}
    print("[П3] тегов с allowlist проектов: %d из %d" % (len(allow), len(catalog)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
