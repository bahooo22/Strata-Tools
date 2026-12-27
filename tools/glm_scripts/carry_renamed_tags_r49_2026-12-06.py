#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Перенос тегов переименованной карточки в ручной слой канона.

Зачем: автоназначения `tag_migrate` считают алиасы словаря по названию и телу. Прежние имена
карточек - реплики чата - содержали термины («ggml», «llama-cpp», «quantization»), и после
осмысленного переименования часть тегов исчезает: по траншу 1 из 40 карточек 17 потеряли часть
набора, 3 - весь. Содержание файла при этом не менялось, поэтому потеря тега есть следствие
косметики имени, а не новый факт о статье. Ручной слой (`article-tags.manual.json`) - штатный
носитель таких решений: он переживает `--write` и объединяется с автопрогоном.

Кап витрины: `tag_migrate` режет автонабор до CAP, а слияние ручного слоя с авто идёт без обрезки,
поэтому перенос полного набора выводит карточку за кап и краснит `--check`. Перенос здесь обрывается
так, чтобы предсказанный итог «авто плюс ручной слой» не превышал CAP, а карточки, которым кап не
дал места, выносятся в список «нужен ручной выбор».

Использование:
    python carry_renamed_tags.py --root DOCS --plan PLAN.json --base-ref HEAD
                                 (--check | --apply | --selftest)
"""
import argparse
import json
import os
import re
import subprocess
import sys

CAP = 6
REPORT = "tag-migration-report.json"
DATE_PREFIX = re.compile(r"^(\d{4}-\d{2}-\d{2})-")


def new_path_of(item):
    """Путь карточки после переименования: дата-префикс сохраняется, хвост заменяется слагом."""
    raw = item["path"].replace("\\", "/")
    d = os.path.dirname(raw)
    m = DATE_PREFIX.match(os.path.basename(raw))
    prefix = (m.group(1) + "-") if m else ""
    return (d + "/" if d else "") + prefix + item["slug"] + ".md"


def read_registry(repo, ref=None):
    """Реестр тегов: из коммита (ref) или с диска."""
    path = "article-tags.json"
    if ref:
        out = subprocess.run(("git", "-C", repo, "show", "%s:%s" % (ref, path)),
                             capture_output=True, text=True, encoding="utf-8")
        if out.returncode != 0:
            raise SystemExit("реестр не читается из %s: %s" % (ref, out.stderr.strip()[:200]))
        return json.loads(out.stdout)
    return json.load(open(os.path.join(repo, path), encoding="utf-8"))


def read_manual(repo):
    path = os.path.join(repo, "article-tags.manual.json")
    if not os.path.isfile(path):
        raise SystemExit("ручной слой не найден: %s" % path)
    return json.load(open(path, encoding="utf-8")), path


def read_auto(repo):
    """Автонабор и его скоринг по пути из отчёта миграции: ключи с origin, отличным от manual.

    Отчёт - единственный носитель знания о том, какие теги дал скоринг и с каким весом: автонабор
    всегда режется до CAP, поэтому свободное место под ручной слой считается по нему, а не по факту
    реестра. Возвращает (auto, scores, err); при отсутствии или битом отчёте - (None, None, текст).
    """
    path = os.path.join(repo, REPORT)
    if not os.path.isfile(path):
        return None, None, "отчёт %s не найден: сначала build, затем tag_migrate --write" % REPORT
    try:
        tags = json.load(open(path, encoding="utf-8"))["tags"]
    except (KeyError, ValueError) as exc:
        return None, None, "отчёт %s не читается: %s" % (REPORT, exc)
    auto, scores = {}, {}
    for p, rows in tags.items():
        auto[p] = set(k for k, v in (rows or {}).items() if v.get("origin") != "manual")
        scores[p] = {k: v.get("score", 0) for k, v in (rows or {}).items()
                     if v.get("origin") != "manual"}
    return auto, scores, None


def ranked_auto(auto_set, scores, path):
    """Автонабор пути, упорядоченный по убыванию скоринга, затем по алфавиту ключа.

    Это тот же критерий, что режет автонабор в `tag_migrate.classify_scored` / `merge_by_base`
    (`sorted(..., key=lambda kv: (-score, key))[:CAP]`), поэтому первые CAP тегов этого списка -
    ровно те, что витрина оставит, если ручной слой пуст.
    """
    s = scores.get(path, {})
    return sorted(auto_set, key=lambda k: (-s.get(k, 0), k))


def final_total(registry, path):
    """Финальный итог витрины для пути: строка реестра, переснятого последним `tag-write`.

    Реестр - источник истины для `tag_migrate --check` и `build_manifest --check`: они меряют именно
    его. Предсказание «авто до записи ∪ ручная строка» врёт, когда автонабор по новому имени меняется
    после пересъёмки (замер транша 2: `topic:benchmarks`, `topic:tests` и другие возвращает уже авто,
    а не ручной слой), поэтому кап меряется по факту, а не по паре «отчёт до записи + ручная строка».
    """
    return set(registry.get(path, []) or [])


def plan_delta(repo, plan, base_ref, auto, scores):
    """Дельта переноса и карточки, выходящие за кап витрины, без записи.

    Нарушение капа меряется по финальному итогу витрины (`final_total`), а не по предсказанию:
    перенос при этом пишется только если весь потерянный набор влезает в кап, иначе карточка идёт
    в список «нужен ручной выбор».
    """
    base = read_registry(repo, base_ref)["tags"]
    cur = read_registry(repo)["tags"]
    manual, _ = read_manual(repo)
    rows, lost_all, shrunk, same = [], 0, 0, 0
    over, outside = [], 0
    for item in plan:
        newp = new_path_of(item)
        old = set(base.get(item["path"], []) or [])
        now = set(cur.get(newp, []) or [])
        manual_now = set(manual.get("tags", {}).get(newp, []) or [])
        missing = sorted(old - now - manual_now)
        if not missing:
            same += 1
        else:
            if not now:
                lost_all += 1
            else:
                shrunk += 1
            rows.append({"path": newp, "was": sorted(old), "now": sorted(now),
                         "add": missing})
        a = auto.get(newp)
        if a is None:
            # Путь вне отчёта (например, освобождён от тегов): меряем тем, что уже в реестре.
            outside += 1
        total = final_total(cur, newp)
        if len(total) > CAP:
            ranked = ranked_auto(a or set(), scores, newp)
            over.append({"path": newp, "n": len(total), "auto": len(a or ()),
                         "room": CAP - len(a or ()),
                         "total": sorted(total),
                         "keep": ranked[:CAP],
                         "drop": sorted(total - set(ranked[:CAP]))})
    over.sort(key=lambda r: r["path"])
    return {"сохранили_или_обогатили": same, "потеряли_часть": shrunk,
            "потеряли_всё": lost_all, "строк_в_manual": len(rows), "rows": rows,
            "нарушений_капа": over, "путей_вне_отчёта": outside}


def apply_plan(repo, d, auto, scores):
    """Пишет перенос в пределах капа и обрезает строки, вышедшие за кап.

    Возвращает путь к файлу, число записанных строк, число обрезанных строк и число снятых
    назначений.
    """
    manual, mpath = read_manual(repo)
    raw0 = open(mpath, encoding="utf-8").read()
    tags = manual.setdefault("tags", {})
    written = 0
    for row in d["rows"]:
        p = row["path"]
        a = auto.get(p, set())
        room = CAP - len(a)
        if len(row["add"]) > room:
            continue
        prev = set(tags.get(p, []) or [])
        merged = sorted(prev | set(row["add"]))
        if merged != sorted(prev):
            tags[p] = merged
            written += 1
    trimmed, dropped, removed = 0, 0, 0
    for row in d["нарушений_капа"]:
        p = row["path"]
        keep = set(row["keep"])
        cur = set(tags.get(p, []) or [])
        extra = sorted(cur - keep)
        if extra:
            # Manual has tags beyond keep: trim to keep.
            if keep:
                tags[p] = sorted(keep)
            else:
                tags.pop(p, None)
            trimmed += 1
            dropped += len(extra)
        elif p in tags:
            # Manual is subset of keep (or empty), but registry still exceeds CAP.
            # The excess comes from stale registry inheritance via carry_manual's merge_sources.
            # Remove the manual entry entirely so merge_sources excludes this path and
            # carry_manual skips the group, breaking the self-perpetuation cycle.
            tags.pop(p, None)
            removed += 1
    manual["tags"] = dict(sorted(tags.items()))
    raw = json.dumps(manual, ensure_ascii=False, indent=1) + "\n"
    if raw != raw0:
        open(mpath, "w", encoding="utf-8", newline="\n").write(raw)
    return mpath, written, trimmed, dropped, removed


def report_delta(d):
    print("дельта: сохранили_или_обогатили %d | потеряли_часть %d | потеряли_всё %d | строк в manual %d"
          % (d["сохранили_или_обогатили"], d["потеряли_часть"], d["потеряли_всё"],
             d["строк_в_manual"]))
    for row in d["rows"][:5]:
        print("   ", row["path"][:58], "+", row["add"])


def report_cap(d):
    print("кап витрины (>%d тегов): нарушений %d | путей вне отчёта %d"
          % (CAP, len(d["нарушений_капа"]), d["путей_вне_отчёта"]))
    if not d["нарушений_капа"]:
        return
    print("нужен ручной выбор:")
    for row in d["нарушений_капа"]:
        print("    %s: %d тегов, остаются %s, снимаются %s"
              % (row["path"][:58], row["n"], row["keep"], row["drop"]))


def dump_json(path, obj):
    open(path, "w", encoding="utf-8", newline="\n").write(
        json.dumps(obj, ensure_ascii=False, indent=1) + "\n")


def selftest():
    """Проверка на искусственном дереве: дельта, запись, идемпотентность, кап."""
    import tempfile
    stamp = "2026-12-06T00:00:00+00:00"
    tmp = tempfile.mkdtemp(prefix="carry-selftest-")
    repo = os.path.join(tmp, "docs")
    os.makedirs(os.path.join(repo, "imported"))
    old = "imported/2026-11-04-реплика-про-квантизацию-9e7f25.md"
    plan = [{"path": old, "slug": "квантизация-kv-по-профилю-q36", "title": "Квантизация KV"}]
    newp = new_path_of(plan[0])
    dump_json(os.path.join(repo, "article-tags.json"),
              {"version": 1, "updatedAt": stamp, "tags": {old: ["topic:quantization", "topic:kv"]},
               "exempt": {}})
    dump_json(os.path.join(repo, "article-tags.manual.json"),
              {"version": 1, "updatedAt": stamp, "note": "тест", "tags": {}, "exempt": {}})
    auto = {newp: {"topic:kv", "topic:quantization"}}
    scores = {newp: {"topic:kv": 5, "topic:quantization": 3}}
    # Новый путь ещё не размечен: база по старому пути даёт два тега, дельта обязана их вернуть.
    d = plan_delta(repo, plan, None, auto, scores)
    assert d["потеряли_всё"] == 1 and d["строк_в_manual"] == 1, d
    assert d["нарушений_капа"] == [] and d["путей_вне_отчёта"] == 0, d
    mpath, written, trimmed, dropped, removed = apply_plan(repo, d, auto, scores)
    m = json.load(open(mpath, encoding="utf-8"))
    assert m["tags"][newp] == ["topic:kv", "topic:quantization"], m["tags"]
    assert (written, trimmed, dropped, removed) == (1, 0, 0, 0), (written, trimmed, dropped, removed)
    d2 = plan_delta(repo, plan, None, auto, scores)
    mpath2, written2, trimmed2, dropped2, removed2 = apply_plan(repo, d2, auto, scores)
    assert (d2["строк_в_manual"], written2, trimmed2, dropped2, removed2) == (0, 0, 0, 0, 0), \
        (d2["строк_в_manual"], written2, trimmed2, dropped2, removed2)
    assert open(mpath2, encoding="utf-8").read() == open(mpath, encoding="utf-8").read(), \
        "повторный запуск изменил файл"
    # Дата-префикс обязан сохраниться, а хвост-хеш - исчезнуть.
    assert newp.startswith("imported/2026-11-04-") and "9e7f25" not in newp, newp

    # Кап: автонабор занят целиком, перенос двух тегов не влезает и писаться не должен.
    cap_repo = os.path.join(tmp, "cap")
    os.makedirs(os.path.join(cap_repo, "imported"))
    cap_old = "imported/2026-11-04-другая-реплика-ff00aa11.md"
    cap_plan = [{"path": cap_old, "slug": "новый-смысл-разбора", "title": "Новый смысл"}]
    cap_newp = new_path_of(cap_plan[0])
    auto_tags = ["topic:a", "topic:b", "topic:c", "topic:d", "topic:e", "topic:f"]
    auto_scores = {k: i + 1 for i, k in enumerate(auto_tags)}
    dump_json(os.path.join(cap_repo, "article-tags.json"),
              {"version": 1, "updatedAt": stamp, "tags": {cap_old: auto_tags}, "exempt": {}})
    dump_json(os.path.join(cap_repo, REPORT),
              {"tags": {cap_newp: {k: {"origin": "auto", "score": auto_scores[k]} for k in auto_tags}}})
    dump_json(os.path.join(cap_repo, "article-tags.manual.json"),
              {"version": 1, "updatedAt": stamp, "tags": {}, "exempt": {}})
    dc = plan_delta(cap_repo, cap_plan, None, {cap_newp: set(auto_tags)},
                    {cap_newp: auto_scores})
    assert dc["строк_в_manual"] == 1 and dc["нарушений_капа"] == [], dc
    _, w, t, dr, rm = apply_plan(cap_repo, dc, {cap_newp: set(auto_tags)}, {cap_newp: auto_scores})
    assert (w, t, dr, rm) == (0, 0, 0, 0), (w, t, dr, rm)
    after = json.load(open(os.path.join(cap_repo, "article-tags.manual.json"), encoding="utf-8"))
    assert after["tags"] == {}, after["tags"]

    # Превышение: итог витрины (реестр) даёт 7 тегов - ручной слой обязан быть обрезан до CAP.
    over_repo = os.path.join(tmp, "over")
    os.makedirs(os.path.join(over_repo, "imported"))
    over_old = "imported/2026-11-04-третья-реплика-bb22cc33.md"
    over_plan = [{"path": over_old, "slug": "третий-смысл-разбора", "title": "Третий смысл"}]
    over_newp = new_path_of(over_plan[0])
    over_auto = ["topic:a", "topic:b", "topic:c", "topic:d", "topic:e"]
    over_manual_only = ["topic:z", "topic:y"]  # ручной слой даёт сверх капа
    over_scores = {k: 10 - i for i, k in enumerate(over_auto)}  # a=10,b=9,c=8,d=7,e=6
    over_total = over_auto + over_manual_only  # 7 тегов в реестре
    dump_json(os.path.join(over_repo, "article-tags.json"),
              {"version": 1, "updatedAt": stamp, "tags": {over_newp: over_total}, "exempt": {}})
    dump_json(os.path.join(over_repo, REPORT),
              {"tags": {over_newp: {k: {"origin": "auto", "score": over_scores[k]} for k in over_auto}}})
    dump_json(os.path.join(over_repo, "article-tags.manual.json"),
              {"version": 1, "updatedAt": stamp,
               "tags": {over_newp: over_auto[:4] + over_manual_only}, "exempt": {}})
    do = plan_delta(over_repo, over_plan, None, {over_newp: set(over_auto)},
                    {over_newp: over_scores})
    assert len(do["нарушений_капа"]) == 1 and do["нарушений_капа"][0]["n"] == 7, do
    assert do["нарушений_капа"][0]["keep"] == over_auto, do["нарушений_капа"]
    _, w, t, dr, rm = apply_plan(over_repo, do, {over_newp: set(over_auto)}, {over_newp: over_scores})
    assert (w, t, dr, rm) == (0, 1, 2, 0), (w, t, dr, rm)
    after = json.load(open(os.path.join(over_repo, "article-tags.manual.json"), encoding="utf-8"))
    assert after["tags"][over_newp] == over_auto, after["tags"]
    # После обрезки реестр должен соответствовать ручному слою; смоделируем пересъёмку.
    dump_json(os.path.join(over_repo, "article-tags.json"),
              {"version": 1, "updatedAt": stamp, "tags": {over_newp: over_auto}, "exempt": {}})
    do2 = plan_delta(over_repo, over_plan, None, {over_newp: set(over_auto)},
                     {over_newp: over_scores})
    assert do2["нарушений_капа"] == [], do2
    before = open(os.path.join(over_repo, "article-tags.manual.json"), encoding="utf-8").read()
    apply_plan(over_repo, do2, {over_newp: set(over_auto)}, {over_newp: over_scores})
    assert open(os.path.join(over_repo, "article-tags.manual.json"),
                encoding="utf-8").read() == before, "повторная обрезка изменила файл"
    print("SELFTEST: PASS (16 проверок: дельта, отсутствие нарушения капа, запись переноса, мера "
          "записи, повторная дельта, повторная мера, байтовая неизменность файла, дата-префикс, "
          "дельта при занятом капе, отказ переноса, пустой ручной слой, мерка нарушения капа по "
          "итоговому итогу витрины, состав остающихся тегов, обрезка превышения, состав ручного слоя "
          "после обрезки, неизменность при повторе)")
    return 0


def main():
    ap = argparse.ArgumentParser(description="Перенос тегов переименованной карточки в manual")
    ap.add_argument("--root", default="C:/Projects/Strata-3060Ti/docs")
    ap.add_argument("--plan", default=None)
    ap.add_argument("--base-ref", default=None,
                    help="коммит-база реестра (по умолчанию рабочий реестр равен базе, дельта пуста)")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.plan or not os.path.isfile(a.plan):
        raise SystemExit("план не найден: %s" % a.plan)
    plan = json.load(open(a.plan, encoding="utf-8"))
    if not a.base_ref:
        raise SystemExit("нужен --base-ref: без базы нечем мерять потерянные теги")
    auto, scores, err = read_auto(a.root)
    if auto is None:
        raise SystemExit(err)
    d = plan_delta(a.root, plan, a.base_ref, auto, scores)
    report_delta(d)
    report_cap(d)
    over = d["нарушений_капа"]
    if a.apply:
        mpath, written, trimmed, dropped, removed = apply_plan(a.root, d, auto, scores)
        print("записано строк manual: %d | обрезано строк: %d, снято назначений: %d | удалено строк: %d"
              % (written, trimmed, dropped, removed))
        auto, scores, err = read_auto(a.root)
        if auto is None:
            raise SystemExit(err)
        after = plan_delta(a.root, plan, a.base_ref, auto, scores)
        over = after["нарушений_капа"]
        print("кап после записи: нарушений %d | путей вне отчёта %d"
              % (len(over), after["путей_вне_отчёта"]))
    print("CAP: %s (нарушений %d)" % ("FAIL" if over else "OK", len(over)))
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main())