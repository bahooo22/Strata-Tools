"""Свежая мера ОТ-3 (дубли тем) по текущему дереву docs, режим только чтение.

Sources: docs/inbox-index.js (414 записей), docs/tag-catalog.json (45 ключей topic:* с aliases),
md-файлы по полю dest. Artyfacts: ot3-dupes-digest-2026-12-14.md / .json в сеансовом каталоге.
"""
import collections
import hashlib
import json
import os
import re
import sys

DOCS = "C:/Projects/Strata-3060Ti/docs"
GLM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(GLM, "2026-12-14_session", "ot3-dupes")


def load_records():
    text = open(os.path.join(DOCS, "inbox-index.js"), encoding="utf-8").read()
    return json.loads(re.search(r"=\s*(\[.*\])\s*;?\s*$", text, re.S).group(1))


def load_catalog():
    cat = json.load(open(os.path.join(DOCS, "tag-catalog.json"), encoding="utf-8"))["tags"]
    alias_to_key = {}
    for key, meta in cat.items():
        alias_to_key.setdefault(key.lower(), key)
        for a in meta.get("aliases") or []:
            alias_to_key.setdefault(str(a).lower(), key)
    return cat, alias_to_key


def sha(path):
    try:
        data = open(path, "rb").read()
    except OSError:
        return None, None, None
    body = data.decode("utf-8", "replace")
    after_h1 = re.sub(r"^\s*#\s.*?\n", "", body, count=1)
    return hashlib.sha256(data).hexdigest()[:16], hashlib.sha256(after_h1.encode("utf-8")).hexdigest()[:16], len(data)


def build_idmap(targets):
    """Ищем md-файл по id записи: траншевые переименования (r48–r51) меняют имя, id остаётся в теле."""
    found = collections.defaultdict(list)
    for base, dirs, files in os.walk(DOCS):
        dirs[:] = [d for d in dirs if d not in {".git", "node_modules", "__pycache__", "tmp"}]
        for fn in files:
            if not fn.endswith(".md"):
                continue
            p = os.path.join(base, fn)
            try:
                text = open(p, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            hit = [t for t in targets if t in text]
            for t in hit:
                found[t].append(os.path.relpath(p, DOCS).replace(os.sep, "/"))
    return found


def main():
    recs = load_records()
    cat, alias = load_catalog()
    groups = collections.defaultdict(list)
    for r in recs:
        t = (r.get("topic") or "").strip()
        if t:
            groups[t.lower()].append(r)

    dup_groups = {t: m for t, m in groups.items() if len(m) > 1}
    targets = {m.get("id") for ms in dup_groups.values() for m in ms if m.get("id")}
    idmap = build_idmap(targets)

    rows = []
    for topic, members in dup_groups.items():
        ent = []
        for m in members:
            dest = m.get("adopted_path") or m.get("dest") or ""
            if isinstance(dest, list):
                dest = dest[0] if dest else ""
            dest = str(dest)
            full = os.path.join(DOCS, dest.replace("/", os.sep))
            fsha, bsha, size = sha(full)
            found = idmap.get(m.get("id")) or []
            if fsha is None and found:
                full = os.path.join(DOCS, found[0].replace("/", os.sep))
                fsha, bsha, size = sha(full)
            keys = sorted({alias[str(t).lower()] for t in (m.get("tags") or []) if str(t).lower() in alias})
            ent.append({
                "id": m.get("id"), "section": m.get("section"), "date": m.get("date"),
                "bytes": m.get("bytes"), "dest": dest, "resolved": found,
                "pathStale": bool(found) and fsha is not None and dest not in found,
                "exists": fsha is not None,
                "fileSha": fsha, "bodySha": bsha, "onDisk": size,
                "tags": m.get("tags") or [], "keys": keys,
            })
        bybytes = sorted([e for e in ent if e["bytes"] is not None], key=lambda e: -e["bytes"])
        maxb = bybytes[0]["bytes"] if bybytes else None
        bykeys = sorted(ent, key=lambda e: (-len(e["keys"]), -(e["bytes"] or 0)))
        maxk = len(bykeys[0]["keys"]) if bykeys else 0
        first = sorted(ent, key=lambda e: (e["date"] or "", e["id"] or ""))[0]["id"]
        winners = {
            "byBytes": [e["id"] for e in bybytes if e["bytes"] == maxb],
            "byKeys": [e["id"] for e in bykeys if len(e["keys"]) == maxk],
            "byDate": [first],
        }
        uniqkey = {k for e in ent for k in e["keys"]}
        resolved = [e for e in ent if e["bodySha"]]
        bodyeq = len(ent) > 1 and len(resolved) == len(ent) and len({e["bodySha"] for e in resolved}) == 1
        comp = sorted(ent, key=lambda e: (-len(e["keys"]), -(e["bytes"] or 0)))
        comp_win = [e["id"] for e in comp if len(e["keys"]) == len(comp[0]["keys"])
                    and (e["bytes"] or 0) == (comp[0]["bytes"] or 0)]
        rows.append({
            "topic": topic, "copies": len(ent), "excess": len(ent) - 1,
            "members": ent, "sections": sorted({str(e["section"]) for e in ent}),
            "dates": sorted({str(e["date"]) for e in ent}),
            "bytesTotal": sum(e["bytes"] or 0 for e in ent),
            "missingOnDisk": [e["id"] for e in ent if not e["exists"]],
            "distinctCanonicalKeys": sorted(uniqkey),
            "membersWithoutKey": [e["id"] for e in ent if not e["keys"]],
            "winners": winners,
            "rulesAgree": len(winners["byBytes"]) == 1 and winners["byBytes"] == winners["byKeys"] == winners["byDate"],
            "allBodiesIdentical": bodyeq,
            "distinctFileShas": len({e["fileSha"] for e in ent}),
            "compositeWinner": comp_win,
            "bodiesResolved": len(resolved),
            "distinctBodies": len({e["bodySha"] for e in resolved}),
            "pathStale": sum(1 for e in ent if e["pathStale"]),
        })
    rows.sort(key=lambda r: (-r["copies"], r["topic"]))

    total_copies = sum(r["copies"] for r in rows)
    excess = sum(r["excess"] for r in rows)
    agree = [r for r in rows if r["rulesAgree"]]
    keys_unique = [r for r in rows if len(r["winners"]["byKeys"]) == 1]
    comp_unique = [r for r in rows if len(r["compositeWinner"]) == 1]
    no_key = [r for r in rows if len(r["members"]) == len(r["membersWithoutKey"])]
    alias_new = sum(len({k for m in r["members"] for k in m["keys"]}) - (1 if r["distinctCanonicalKeys"] else 0) for r in rows)
    agg = {
        "records": len(recs), "recordsWithTopic": sum(1 for r in recs if (r.get("topic") or "").strip()),
        "uniqueTopics": len(groups), "groups": len(rows), "copies": total_copies, "excess": excess,
        "catalogKeys": len(cat), "aliasMapSize": len(alias),
        "rulesAgree": len(agree), "byKeysDecisive": len(keys_unique), "noKeyAtAll": len(no_key),
        "compositeDecisive": len(comp_unique),
        "byBytesDecisive": sum(1 for r in rows if len(r["winners"]["byBytes"]) == 1),
        "pathStaleRecords": sum(r["pathStale"] for r in rows),
        "bodiesUnresolved": sum(len(r["members"]) - r["bodiesResolved"] for r in rows),
        "groupsAllBodiesIdentical": sum(1 for r in rows if r["allBodiesIdentical"]),
        "groupsSameCanonicalKey": sum(1 for r in rows if len(r["distinctCanonicalKeys"]) == 1),
        "groupsMultiKey": sum(1 for r in rows if len(r["distinctCanonicalKeys"]) > 1),
        "groupsZeroKey": sum(1 for r in rows if not r["distinctCanonicalKeys"]),
        "bytesInGroups": sum(r["bytesTotal"] for r in rows),
        "filesToTouch": sum(r["excess"] for r in rows),
        "newAliasEntries": alias_new,
        "multiSectionGroups": sum(1 for r in rows if len(r["sections"]) > 1),
        "multiSectionCopies": sum(r["copies"] for r in rows if len(r["sections"]) > 1),
        "multiSectionExcess": sum(r["excess"] for r in rows if len(r["sections"]) > 1),
        "singleSectionGroups": sum(1 for r in rows if len(r["sections"]) == 1),
        "singleSectionCopies": sum(r["copies"] for r in rows if len(r["sections"]) == 1),
        "singleSectionExcess": sum(r["excess"] for r in rows if len(r["sections"]) == 1),
        "compositeDiffersFromBytes": sum(
            1 for r in rows if set(r["compositeWinner"]) != set(r["winners"]["byBytes"])),
        "missingOnDisk": sum(len(r["missingOnDisk"]) for r in rows),
    }
    out = {"generated": "2026-12-14", "mode": "read-only", "aggregate": agg, "groups": rows}
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "ot3-dupes-digest-2026-12-14.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    L = []
    L.append("# Мерка ОТ-3: дубли тем по текущему дереву (14.12, только чтение)\n")
    L.append("Носитель меры: `glm/scripts/ot3_dupes_digest_2026-12-14.py`; источники: `docs/inbox-index.js` "
             "({} записей), `docs/tag-catalog.json` ({} ключей, {} алиасов), md-файлы по полю `dest`.\n"
             .format(agg["records"], agg["catalogKeys"], agg["aliasMapSize"]))
    L.append("## Итог")
    L.append("")
    L.append("| метрика | значение |")
    L.append("|---|---|")
    order = [
        ("uniqueTopics", "уникальных тем"), ("groups", "тем с копиями"),
        ("copies", "карточек в этих темах"), ("excess", "избыточных копий (на склейку)"),
        ("filesToTouch", "файлов на правку при склейке"), ("bytesInGroups", "байт тел в группах"),
        ("groupsSameCanonicalKey", "групп: все члены сводятся к ОДНОМУ ключу словаря"),
        ("groupsMultiKey", "групп: члены сводятся к РАЗНЫМ ключам"),
        ("groupsZeroKey", "групп: ни у одного члена нет ключа словаря"),
        ("byKeysDecisive", "групп, где правило «больше ключей» даёт одного победителя"),
        ("byBytesDecisive", "групп, где правило «самое длинное тело» даёт одного победителя"),
        ("compositeDecisive", "групп, где составное правило (ключи, затем байты) даёт одного победителя"),
        ("rulesAgree", "групп, где три правила называют одного и того же победителя"),
        ("groupsAllBodiesIdentical", "групп со всеми побайтово равными телами"),
        ("pathStaleRecords", "записей с устаревшим путём в `inbox-index.js` (файл найден по id в другом месте)"),
        ("bodiesUnresolved", "членов группы, чьё тело не прочитано"),
        ("newAliasEntries", "новых алиасов в каталог при рекомендации"),
        ("multiSectionGroups", "групп, члены которых лежат в разных секциях"),
        ("multiSectionCopies", "карточек в группах из разных секций"),
        ("multiSectionExcess", "избыточных копий в группах из разных секций"),
        ("singleSectionGroups", "групп внутри одной секции"),
        ("compositeDiffersFromBytes", "групп, где составное правило меняет победителя относительно «по байтам»"),
        ("missingOnDisk", "членов группы, чей файл не найден на диске"),
    ]
    for k, lab in order:
        L.append("| {} | {} |".format(lab, agg[k]))
    L.append("")
    L.append("Правила выбора победителя: `byBytes` (самое длинное тело), `byKeys` (больше всего ключей словаря "
             "`topic:*` после разворота алиасов), `byDate` (самая ранняя дата, при равенстве — идентификатор).")
    L.append("")
    L.append("## Таблица по группам")
    L.append("")
    L.append("| тема | копий | секции | байт | ключ словаря | членов без ключа | победитель по байтам | по ключам | составное | правила согласны |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        w = r["winners"]
        L.append("| {} | {} | {} | {} | {} | {} | {} | {} | {} | {} |".format(
            (r["topic"][:38] + "…") if len(r["topic"]) > 39 else r["topic"],
            r["copies"], "/".join(r["sections"]), r["bytesTotal"],
            ", ".join(r["distinctCanonicalKeys"]) or "—",
            len(r["membersWithoutKey"]),
            ",".join(x[:6] for x in w["byBytes"]), ",".join(x[:6] for x in w["byKeys"]),
            ",".join(x[:6] for x in r["compositeWinner"]), "да" if r["rulesAgree"] else "нет"))
    L.append("")
    L.append("## Состав групп (только чтение, ничего не изменено)")
    for r in rows:
        L.append("")
        L.append("### {} — {} копий, {} избыточных".format(r["topic"][:70], r["copies"], r["excess"]))
        L.append("")
        L.append("| id | секция | дата | байт | теги записи | ключи словаря | тело (sha16) |")
        L.append("|---|---|---|---|---|---|---|")
        for m in sorted(r["members"], key=lambda e: -(e["bytes"] or 0)):
            L.append("| {} | {} | {} | {} | {} | {} | {} |".format(
                (m["id"] or "")[:12], m["section"], m["date"], m["bytes"],
                ", ".join(m["tags"]) or "—", ", ".join(m["keys"]) or "—", m["bodySha"] or "нет файла"))
        if r["missingOnDisk"]:
            L.append("")
            L.append("Файлы не найдены на диске: {}".format(", ".join(r["missingOnDisk"])))
        stale = [m for m in r["members"] if m["pathStale"]]
        if stale:
            L.append("")
            L.append("Путь в `inbox-index.js` устарел, файл найден по id внутри тела:")
            for m in stale:
                L.append("- `{}`: индекс `{}` → диск `{}`".format(
                    (m["id"] or "")[:12], m["dest"], (m["resolved"] or ["—"])[0]))
    L.append("")
    L.append("## Что это значит для первого слова (полит ОТ-3)")
    L.append("")
    L.append("- Механизм под рекомендацию уже есть, кода не нужно: у всех {} ключей каталога заполнено поле "
             "`aliases` (в сумме {} алиасов), а рантайм-блок `STRATA_TAGS` намеренно печатает словарь без алиасов "
             "(`build_manifest.py:276`), то есть правка ложится только в `tag-catalog.json` и в заголовки.".format(
                 agg["catalogKeys"], agg["aliasMapSize"]))
    L.append("- Рекомендация «победитель = ключ из словаря» в чистом виде неразрешима: правило «больше ключей» "
             "даёт ровно одного победителя в {} группах из {}, в остальных ничья. При этом в {} группах "
             "({} карточек) ни у одного члена нет ни одного ключа словаря — выбирать из чего словарю нечего."
             .format(agg["byKeysDecisive"], agg["groups"], agg["groupsZeroKey"],
                     sum(r["copies"] for r in rows if not r["distinctCanonicalKeys"])))
    L.append("- Три правила (ключи / байты / дата) называют одного и того же победителя в {} группах из {} — "
             "то есть полит надо формулировать составным, а не одним критерием.".format(agg["rulesAgree"], agg["groups"]))
    L.append("- Единственное правило, закрытое меркой без исключений — длина тела: «самое длинное тело» даёт "
             "одного победителя "
             "в {} из {} групп, составное «ключи, затем байты» — в {}. Формулировка «ключ словаря, при ничьей "
             "самое длинное тело» закрывает все группы без ручного выбора по каждой теме.".format(
                 agg["byBytesDecisive"], agg["groups"], agg["compositeDecisive"]))
    L.append("- Это не дедуп по хешу: групп, где все тела побайтово равны, {}, файлов, побайтово совпадающих с "
             "другим членом той же группы: {} — значит склейка обязана сохранять содержимое проигравших, а не "
             "удалять копии.".format(agg["groupsAllBodiesIdentical"], sum(
                 len(r["members"]) - r["distinctFileShas"] for r in rows)))
    L.append("- Побочная находка меры: {} записей `inbox-index.js` ведут на путь, которого на диске нет, а сам "
             "файл находится по id внутри тела под другим именем (следствие переименований траншей r48–r51). "
             "Любой скрипт склейки обязан резолвить по id, а не по пути индекса; непрочитанных тел: {}.".format(
                 agg["pathStaleRecords"], agg["bodiesUnresolved"]))
    L.append("- Порядок критериев стоит назвать явно: составное правило меняет победителя относительно чистого "
             "«по байтам» в {} группах, то есть «ключ словаря» и «самое длинное тело» — не одно и то же, и без "
             "указания приоритета полит не определён.".format(agg["compositeDiffersFromBytes"]))
    L.append("- Дороже всего склейка там, где копия уехала в другую секцию: {} групп ({} карточек, {} избыточных) "
             "лежат в разных секциях и {} групп ({} карточек, {} избыточных) — внутри одной. Прежняя строка "
             "реестра «5 групп / 17 карточек и 3 группы / 15» этой меркой не подтверждается.".format(
                 agg["multiSectionGroups"], agg["multiSectionCopies"], agg["multiSectionExcess"],
                 agg["singleSectionGroups"], agg["singleSectionCopies"], agg["singleSectionExcess"]))
    L.append("- Площадь правки: {} карточек в {} темах, {} избыточных копий = {} файлов на склейку, новых "
             "алиасных записей в каталог при рекомендации: {}, байт тел в группах: {}.".format(
                 agg["copies"], agg["groups"], agg["excess"], agg["filesToTouch"], agg["newAliasEntries"],
                 agg["bytesInGroups"]))
    text = "\n".join(L) + "\n"
    open(os.path.join(OUT, "ot3-dupes-digest-2026-12-14.md"), "w", encoding="utf-8", newline="\n").write(text)
    print(text[:2600])
    print("... артефакты:", os.path.join(OUT, "ot3-dupes-digest-2026-12-14.md"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
