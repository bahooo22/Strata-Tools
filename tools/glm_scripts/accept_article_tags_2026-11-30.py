#!/usr/bin/env python3
"""Числовая приёмка реестра per-file тегов docs (пункт #80).

Проверяет связно четыре носителя: словарь tag-catalog.json, реестр article-tags.json,
сборку data.js и corpus.jsonl (привязка тега к проекту). Выход — вердикт PASS или список
блокеров; rc=0 только при PASS.

Запуск:
    python -X utf8 accept_article_tags_2026-11-30.py --docs КАТАЛОГ_ИЛИ_КОПИЯ/docs
    python -X utf8 accept_article_tags_2026-11-30.py --docs ... --build --scope
    python -X utf8 accept_article_tags_2026-11-30.py --selftest

Сампроверка сажает по одному дефекту каждого класса и требует, чтобы мерка их покраснила.
"""
import argparse
import json
import re
import os
import sys

CAP = 6
WRAPPER = ("version", "updatedAt", "tags")


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def catalog_tags(catalog, blockers):
    for key in WRAPPER:
        if key not in catalog:
            blockers.append("CATALOG: нет верхнего поля %s" % key)
    tags = catalog.get("tags")
    if not isinstance(tags, dict) or not tags:
        blockers.append("CATALOG: tags пуст или не словарь")
        return {}
    for key, meta in tags.items():
        if not key.startswith("topic:"):
            blockers.append("CATALOG: ключ без префикса topic: — %s" % key)
        if not isinstance(meta, dict):
            blockers.append("CATALOG: запись %s не объект" % key)
            continue
        if not (meta.get("label") or "").strip():
            blockers.append("CATALOG: %s без label" % key)
        for field in ("stop", "projects"):
            if field not in meta:
                blockers.append("CATALOG: %s без поля %s" % (key, field))
            elif not isinstance(meta[field], list):
                blockers.append("CATALOG: %s — %s не список" % (key, field))
        # Пустой projects — законный универсальный тег (project_ok: if not projects: return True),
        # поэтому мера требует наличия списка, а не его непустоты.
    return tags


def _js_array(text, marker):
    start = text.find(marker)
    if start < 0:
        return None, "DATAJS: блока %s нет" % marker
    arr = text.find("[", start)
    if arr < 0:
        return None, "DATAJS: после %s нет массива" % marker
    try:
        recs, _ = json.JSONDecoder().raw_decode(text[arr:])
    except json.JSONDecodeError as exc:
        return None, "DATAJS: массив %s не разбирается (%s)" % (marker, exc.msg)
    if not isinstance(recs, list):
        return None, "DATAJS: %s — не список" % marker
    return recs, None


def _js_object_or_array(text, marker):
    """Значение блока вида `window.X = ...;` — словарь или список объектов."""
    start = text.find(marker)
    if start < 0:
        return None, None
    opener = text.find("{", start)
    bracket = text.find("[", start)
    if opener < 0 and bracket < 0:
        return None, "DATAJS: после %s нет значения" % marker
    cut = min(v for v in (opener, bracket) if v >= 0)
    try:
        value, _ = json.JSONDecoder().raw_decode(text[cut:])
    except json.JSONDecodeError as exc:
        return None, "DATAJS: блок %s не разбирается (%s)" % (marker, exc.msg)
    return value, None


def datajs_records(path):
    """Полные записи `window.STRATA_DOCS` и ключи `window.STRATA_TAGS`.

    Возвращает (записи, ключи_облака, ошибка). Ключи — None, если блок не эмитится: это
    отдельный вердикт меры, а не отсутствующий вход.
    """
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    recs, err = _js_array(text, "window.STRATA_DOCS")
    if err:
        return None, None, err
    rt, err = _js_object_or_array(text, "window.STRATA_TAGS")
    if err:
        return recs, None, err
    if rt is None:
        return recs, None, None
    if isinstance(rt, dict):
        keys = set(rt.keys())
    else:
        keys = {r.get("key") for r in rt if isinstance(r, dict) and r.get("key")}
    return recs, keys, None


def datajs_paths(path):
    """Пути документов из собранного data.js (плоские записи window.STRATA_DOCS).

    Возвращает (пути, ошибка). Ошибка обязательна, если блок найден, но не разобрался:
    молчаливый None превращал бы сломанную мерку в зелёный пропуск проверки покрытия.
    """
    recs, _, err = datajs_records(path)
    if err or recs is None:
        return None, err or "DATAJS: записей нет"
    return [r.get("path") for r in recs if isinstance(r, dict) and r.get("path")], None


def resolve_keys(entries, path):
    """Как tags_for_path в сборщике: точный путь, база без .ru/.en, затем вариант базы."""
    if entries.get(path):
        return list(entries[path])
    stem = re.sub(r"\.(ru|en)\.md$", ".md", path)
    if entries.get(stem):
        return list(entries[stem])
    for variant in (stem[:-3] + ".ru.md", stem[:-3] + ".en.md"):
        if entries.get(variant):
            return list(entries[variant])
    return []


def check_build(reg, cat, records, runtime_keys):
    """Сверка собранного data.js с реестром: поле tags и блок STRATA_TAGS."""
    blockers, stats = [], {}
    entries = reg.get("tags") or {}
    if records is None:
        return ["BUILD: записей STRATA_DOCS нет"], stats
    missing = [r.get("path") for r in records if "tags" not in r]
    if missing:
        blockers.append("BUILD: %d записей data.js без поля tags — %s"
                        % (len(missing), ", ".join(str(p) for p in missing[:3])))
    mismatch, over = [], []
    nonempty = 0
    for rec in records:
        path = rec.get("path")
        if not path or "tags" not in rec:
            continue
        got = rec.get("tags")
        if not isinstance(got, list):
            blockers.append("BUILD: %s — tags не список" % path)
            continue
        want = resolve_keys(entries, path)
        if set(got) != set(want):
            mismatch.append(path)
        if len(got) > CAP:
            over.append(path)
        if got:
            nonempty += 1
    stats["build_records"] = len(records)
    stats["build_with_tags_field"] = len(records) - len(missing)
    stats["build_nonempty_tags"] = nonempty
    stats["build_registry_records"] = len(entries)
    if mismatch:
        blockers.append("BUILD: %d записей расходятся с реестром — %s"
                        % (len(mismatch), ", ".join(mismatch[:3])))
    if over:
        blockers.append("BUILD: %d записей сверх потолка %s — %s"
                        % (len(over), CAP, ", ".join(over[:3])))
    cat_keys = set((cat.get("tags") or {}).keys())
    if runtime_keys is None:
        blockers.append("BUILD: window.STRATA_TAGS не эмитится (функция tags_runtime_block не вызвана)")
    else:
        unknown = sorted(runtime_keys - cat_keys)
        unused = sorted(cat_keys - runtime_keys)
        if unknown:
            blockers.append("BUILD: STRATA_TAGS вне словаря — %s" % ", ".join(unknown[:5]))
        if unused:
            blockers.append("BUILD: %d тегов словаря не попали в STRATA_TAGS — %s"
                            % (len(unused), ", ".join(unused[:5])))
        stats["build_runtime_tags"] = len(runtime_keys)
    return blockers, stats


def corpus_projects(path):
    """path -> project из inputs/corpus.jsonl; None, если носителя нет (отдельный вердикт)."""
    if not path or not os.path.isfile(path):
        return None
    out = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if rec.get("path"):
                out[rec["path"]] = rec.get("project")
    return out


def check_scope(reg, cat, projects):
    """Этап 5: тег с allowlist проекта не имеет права назначаться документу ДРУГОГО названного
    проекта. Документ без проекта (project == "other", 160 путей корзины) судить allowlist'ом
    нельзя: реатрибуция проектов прямо вынесена из объёма плана, поэтому он идёт отдельным
    счётчиком, а не блокером. Пустой project (None) остаётся блокером — это сломанный носитель."""
    blockers, hits = [], []
    entries = reg.get("tags") or {}
    catalog = cat.get("tags") or {}
    specific = universal = unknown = absent_path = unclassified = 0
    for path, keys in entries.items():
        if not isinstance(keys, list):
            continue
        if path not in projects:
            absent_path += 1
            continue
        proj = projects[path]
        for key in keys:
            meta = catalog.get(key)
            if not isinstance(meta, dict):
                continue
            allow = meta.get("projects") or []
            if not allow:
                universal += 1
                continue
            if proj is None:
                unknown += 1
            elif proj == "other":
                unclassified += 1
            elif proj not in allow:
                hits.append("%s [%s] -> %s" % (path, proj, key))
            else:
                specific += 1
    stats = {
        "scope_specific_assigns": specific,
        "scope_universal_assigns": universal,
        "scope_unclassified_other": unclassified,
        "scope_violations": len(hits),
        "scope_project_missing": unknown,
        "scope_registry_paths_out_of_corpus": absent_path,
    }
    if hits:
        blockers.append("SCOPE: %d назначений вне allowlist названного проекта — %s"
                        % (len(hits), "; ".join(hits[:5])))
    if unknown:
        blockers.append("SCOPE: %d назначений с пустым project в corpus — allowlist не судится" % unknown)
    if absent_path:
        blockers.append("SCOPE: %d путей реестра нет в corpus — их allowlist не проверен" % absent_path)
    return blockers, stats


def check(reg, cat, docs=None):
    blockers = []
    stats = {}
    tags = catalog_tags(cat, blockers)
    for key in WRAPPER:
        if key not in reg:
            blockers.append("REGISTRY: нет верхнего поля %s" % key)
    entries = reg.get("tags")
    if not isinstance(entries, dict):
        blockers.append("REGISTRY: tags не словарь")
        return blockers, stats
    exempt = reg.get("exempt") or {}
    if not isinstance(exempt, dict):
        blockers.append("REGISTRY: exempt не словарь")
        exempt = {}
    for path, reason in exempt.items():
        if not (reason or "").strip():
            blockers.append("REGISTRY: exempt без причины — %s" % path)
    # exempt сильнее авто-тега в сборщике (build_manifest.tags_for_path), поэтому путь в обоих
    # блоках означает, что реестр обещает теги, которых в сборке не будет.
    conflict = sorted(p for p in set(entries) & set(exempt)
                      if isinstance(entries.get(p), list) and entries[p])
    stats["registry_tags_exempt_overlap"] = len(conflict)
    if conflict:
        blockers.append("REGISTRY: %d путей одновременно в tags и exempt — %s"
                        % (len(conflict), ", ".join(conflict[:3])))
    unknown = {}
    over = []
    per_doc = []
    hist = {}
    for path, keys in entries.items():
        if not isinstance(keys, list):
            blockers.append("REGISTRY: %s — теги не список" % path)
            continue
        if len(keys) > CAP:
            over.append(path)
        hist[len(keys)] = hist.get(len(keys), 0) + 1
        per_doc.append(len(keys))
        for key in keys:
            if key not in tags:
                unknown[key] = unknown.get(key, 0) + 1
    for key, hits in sorted(unknown.items(), key=lambda kv: -kv[1]):
        blockers.append("REGISTRY: тег %s (%d документов) нет в словаре" % (key, hits))
    if over:
        blockers.append("REGISTRY: %d документов сверх потолка %s — %s"
                        % (len(over), CAP, ", ".join(sorted(over)[:5])))
    variants = {}
    for path, keys in entries.items():
        if not isinstance(keys, list):
            continue
        base = re.sub(r"\.(ru|en)\.md$", ".md", path)
        variants.setdefault(base, []).append((path, tuple(sorted(keys))))
    for base, group in variants.items():
        if len(group) < 2:
            continue
        distinct = {tags for _, tags in group}
        if len(distinct) > 1:
            blockers.append("VARIANT: %s и языковой вариант размечены по-разному — %s"
                            % (base, ", ".join(sorted(p for p, _ in group))))

    if docs is not None:
        empty = [p for p in docs if not resolve_keys(entries, p) and p not in exempt]
        ghosts = [p for p in entries if p not in set(docs)]
        stats["docs_on_disk"] = len(docs)
        stats["docs_bez_tegow_i_bez_exempt"] = len(empty)
        if empty:
            blockers.append("DATAJS: %d документов без тегов и без exempt — %s"
                            % (len(empty), ", ".join(empty[:5])))
        if ghosts:
            blockers.append("REGISTRY: %d путей нет на диске — %s"
                            % (len(ghosts), ", ".join(sorted(ghosts)[:5])))
    tagged = sum(1 for n in per_doc if n)
    stats["registry_records"] = len(entries)
    stats["docs_tagged"] = tagged
    stats["docs_exempt"] = len(exempt)
    stats["tags_total"] = len(tags)
    stats["mean_tags"] = round(sum(per_doc) / tagged, 2) if tagged else 0
    stats["max_tags"] = max(per_doc) if per_doc else 0
    stats["histogram"] = dict(sorted(hist.items()))
    return blockers, stats


def selftest():
    cat_ok = {"version": 1, "updatedAt": "2026-11-30",
              "tags": {"topic:kv": {"label": "KV", "note": "n", "aliases": [],
                                    "projects": ["strata"], "stop": []}}}
    reg_ok = {"version": 1, "updatedAt": "2026-11-30",
              "tags": {"measurements/a.md": ["topic:kv"]}, "exempt": {}}
    flat = {"topic:kv": cat_ok["tags"]["topic:kv"]}
    cases = [
        ("плоский каталог без обёртки", flat, reg_ok, None, "CATALOG"),
        ("ключ тега без префикса topic:", {"version": 1, "updatedAt": "x",
                                           "tags": {"kv": {"label": "KV", "projects": ["s"], "stop": []}}},
         reg_ok, None, "без префикса"),
        ("реестр со ссылкой на неизвестный тег", cat_ok,
         {"version": 1, "updatedAt": "x", "tags": {"measurements/a.md": ["topic:nope"]},
          "exempt": {}}, None, "нет в словаре"),
        ("превышение потолка", cat_ok,
         {"version": 1, "updatedAt": "x", "tags": {"a.md": ["topic:kv"] * 7}, "exempt": {}},
         None, "сверх потолка"),
        ("exempt без причины", cat_ok,
         {"version": 1, "updatedAt": "x", "tags": {}, "exempt": {"a.md": ""}}, None,
         "exempt без причины"),
        ("один путь в tags и в exempt", cat_ok,
         {"version": 1, "updatedAt": "x", "tags": {"a.md": ["topic:kv"]},
          "exempt": {"a.md": "служебный"}}, None, "одновременно в tags и exempt"),
        ("документ на диске без тегов и без exempt", cat_ok, reg_ok,
         ["measurements/a.md", "measurements/b.md"], "без тегов и без exempt"),
        ("языковой вариант размечен иначе", cat_ok,
         {"version": 1, "updatedAt": "x",
          "tags": {"guides/a.md": ["topic:kv"], "guides/a.ru.md": ["topic:kv", "topic:mtp"]},
          "exempt": {}}, None, "размечены по-разному"),
        ("английский вариант размечен иначе", cat_ok,
         {"version": 1, "updatedAt": "x",
          "tags": {"guides/b.md": ["topic:kv"], "guides/b.en.md": ["topic:mtp"]},
          "exempt": {}}, None, "размечены по-разному"),
        ("путь реестра отсутствует на диске", cat_ok,
         {"version": 1, "updatedAt": "x", "tags": {"gone.md": ["topic:kv"]}, "exempt": {}},
         ["measurements/a.md"], "нет на диске"),
        ("тег без поля projects", {"version": 1, "updatedAt": "x",
                                   "tags": {"topic:kv": {"label": "KV", "stop": []}}},
         reg_ok, None, "без поля projects"),
        ("projects не список", {"version": 1, "updatedAt": "x",
                                "tags": {"topic:kv": {"label": "KV", "projects": "strata",
                                                     "stop": []}}},
         reg_ok, None, "не список"),
    ]
    fails = 0
    for name, cat, reg, docs, needle in cases:
        blockers, _ = check(reg, cat, docs)
        if not any(needle in b for b in blockers):
            print("SELFTEST FAIL: %s -> мерка молчит" % name)
            fails += 1
    blockers, stats = check(reg_ok, cat_ok, ["measurements/a.md"])
    if blockers or stats["docs_tagged"] != 1:
        print("SELFTEST FAIL: чистый вход покраснел: %s" % blockers)
        fails += 1
    quiet = {"version": 1, "updatedAt": "x", "tags": {"a.md": []}, "exempt": {"a.md": "служебный"}}
    blockers, _ = check(quiet, cat_ok, ["a.md"])
    if blockers:
        print("SELFTEST FAIL: exempt с пустым списком тегов покраснел как конфликт: %s" % blockers)
        fails += 1
    inheritance = {"version": 1, "updatedAt": "x",
                   "tags": {"guides/a.en.md": ["topic:kv"]}, "exempt": {}}
    blockers, _ = check(inheritance, cat_ok, ["guides/a.md", "guides/a.ru.md", "guides/a.en.md"])
    if blockers:
        print("SELFTEST FAIL: наследование варианта не резолвится: %s" % blockers)
        fails += 1
    cat_univ = {"version": 1, "updatedAt": "x",
                "tags": {"topic:kv": {"label": "KV", "note": "n", "aliases": [],
                                      "projects": [], "stop": []}}}
    blockers, _ = check(reg_ok, cat_univ, ["measurements/a.md"])
    if blockers:
        print("SELFTEST FAIL: универсальный тег (projects []) покраснел: %s" % blockers)
        fails += 1
    # Класс BUILD: сборка обязана донести реестр до рантайма. Контроль — чистая сборка зелёная,
    # каждый посадженный дефект — красная.
    rt_ok = {"topic:kv"}
    build_clean = [{"path": "measurements/a.md", "tags": ["topic:kv"]}]
    cases_build = [
        ("записи без поля tags", [{"path": "measurements/a.md"}], rt_ok, "без поля tags"),
        ("tags сборки расходятся с реестром",
         [{"path": "measurements/a.md", "tags": []}], rt_ok, "расходятся с реестром"),
        ("tags сборки сверх потолка",
         [{"path": "measurements/a.md", "tags": ["topic:kv"] * 7}], rt_ok, "сверх потолка"),
        ("STRATA_TAGS не эмитится", build_clean, None, "STRATA_TAGS не эмитится"),
        ("STRATA_TAGS с ключом вне словаря", build_clean, {"topic:kv", "topic:nope"},
         "STRATA_TAGS вне словаря"),
        ("STRATA_TAGS потерял тег словаря", build_clean, set(), "не попали в STRATA_TAGS"),
    ]
    for name, recs, rt, needle in cases_build:
        blockers, _ = check_build(reg_ok, cat_ok, recs, rt)
        if not any(needle in b for b in blockers):
            print("SELFTEST FAIL: %s -> мерка молчит" % name)
            fails += 1
    blockers, stats = check_build(reg_ok, cat_ok, build_clean, rt_ok)
    if blockers or stats["build_nonempty_tags"] != 1:
        print("SELFTEST FAIL: чистая сборка покраснела: %s" % blockers)
        fails += 1
    # Класс SCOPE: allowlist проекта судится по corpus.jsonl; универсальный тег не считается.
    cases_scope = [
        ("назначение документу чужого проекта", {"measurements/a.md": "tezam-parser"},
         "вне allowlist названного проекта"),
        ("назначение с пустым project в corpus", {"measurements/a.md": None}, "пустым project"),
        ("пути реестра отсутствуют в corpus", {}, "нет в corpus"),
    ]
    for name, projects, needle in cases_scope:
        blockers, _ = check_scope(reg_ok, cat_ok, projects)
        if not any(needle in b for b in blockers):
            print("SELFTEST FAIL: %s -> мерка молчит" % name)
            fails += 1
    blockers, stats = check_scope(reg_ok, cat_ok, {"measurements/a.md": "strata"})
    cat_univ_scope = {"version": 1, "updatedAt": "2026-11-30",
                      "tags": {"topic:kv": {"label": "KV", "note": "n", "aliases": [],
                                            "projects": [], "stop": []}}}
    blockers_u, stats_u = check_scope(reg_ok, cat_univ_scope, {"measurements/a.md": "tezam-parser"})
    if blockers or stats["scope_specific_assigns"] != 1:
        print("SELFTEST FAIL: чистый scope покраснел: %s" % blockers)
        fails += 1
    if blockers_u or stats_u["scope_universal_assigns"] != 1:
        print("SELFTEST FAIL: универсальный тег покраснел или не посчитан: %s / %s"
              % (blockers_u, stats_u))
        fails += 1
    blockers_o, stats_o = check_scope(reg_ok, cat_ok, {"measurements/a.md": "other"})
    if blockers_o or stats_o["scope_unclassified_other"] != 1 or stats_o["scope_violations"] != 0:
        print("SELFTEST FAIL: документ корзины other не переведён в отдельный счётчик: %s / %s"
              % (blockers_o, stats_o))
        fails += 1
    print("SELFTEST %s (классов %d)"
          % ("PASS" if not fails else "FAIL %d" % fails,
             len(cases) + len(cases_build) + len(cases_scope) + 5))
    return 1 if fails else 0


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", help="каталог docs с tag-catalog.json и article-tags.json")
    ap.add_argument("--catalog")
    ap.add_argument("--registry")
    ap.add_argument("--datajs")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--build", action="store_true",
                    help="плюс сверка собранного data.js с реестром (поле tags, STRATA_TAGS)")
    ap.add_argument("--scope", action="store_true",
                    help="плюс сверка allowlist проекта по inputs/corpus.jsonl (этап 5)")
    ap.add_argument("--corpus", help="corpus.jsonl с полем project (по умолчанию ../inputs относительно --docs)")
    args = ap.parse_args(argv[1:])
    if args.selftest:
        return selftest()
    base = args.docs
    cat = args.catalog or (os.path.join(base, "tag-catalog.json") if base else None)
    reg = args.registry or (os.path.join(base, "article-tags.json") if base else None)
    data = args.datajs or (os.path.join(base, "data.js") if base else None)
    if not cat or not reg:
        print("Нужны --docs или пары --catalog/--registry")
        return 2
    for p in (cat, reg):
        if not os.path.isfile(p):
            print("Носителя нет на диске: %s" % p)
            return 2
    docs = None
    if data and os.path.isfile(data):
        docs, err = datajs_paths(data)
        if err:
            print(err)
            return 1
    elif data:
        print("data.js не найден: %s — проверка покрытия пропускается явно" % data)
    cat_obj = load_json(cat)
    reg_obj = load_json(reg)
    blockers, stats = check(reg_obj, cat_obj, docs)
    if args.build:
        if not (data and os.path.isfile(data)):
            print("BUILD: data.js недоступен — проверка сборки не состоялась")
            return 2
        recs, rt, err = datajs_records(data)
        if err:
            print(err)
            return 1
        build_blockers, build_stats = check_build(reg_obj, cat_obj, recs, rt)
        blockers += build_blockers
        stats.update(build_stats)
    if args.scope:
        corpus = args.corpus or (os.path.normpath(os.path.join(base, "..", "inputs", "corpus.jsonl"))
                                 if base else None)
        projects = corpus_projects(corpus)
        if projects is None:
            print("SCOPE: corpus.jsonl недоступен: %s — проверка allowlist не состоялась" % corpus)
            return 2
        scope_blockers, scope_stats = check_scope(reg_obj, cat_obj, projects)
        blockers += scope_blockers
        stats.update(scope_stats)
    if docs is None:
        stats["docs_on_disk"] = "не читался"
    for key in sorted(stats):
        print("%s = %s" % (key, stats[key]))
    if blockers:
        print("VERDICT=REJECTED")
        for b in blockers:
            print("  " + b)
        return 1
    print("VERDICT=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
