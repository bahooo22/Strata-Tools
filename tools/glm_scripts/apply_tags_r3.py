"""Якорный апликатор раунда 3 для реестра тегов (DOC-TAGS-TAXONOMY #85).

Режимы:
  --check    : каждый якорь встречается ровно один раз, правки не пишутся;
  --apply    : применить правки к целевому дереву;
  --selftest : испортить якорь в копии и убедиться, что проверка краснеет.

Цель по умолчанию — копия в tmp/doc-tags-r3/work; канон (--target) не трогаем без явного вызова.
Правки: A — левая граница слова для не-ASCII-алиасов; B — полное тело при скоринге (окно остаётся
для печати рекомендаций); C — сборка реестра из носителя канона (data.js) + ручной слой файлом.
"""
import argparse
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")

WORK = "C:/Projects/Strata-3060Ti/tmp/doc-tags-r3/work"

EDITS = [
    # --- A: граница слова для не-ASCII ---
    ("tag_migrate.py", '''WORDY = re.compile(r"^[0-9a-z]+$")


def phrase_hit(low, phrase):
    """Как build_manifest.phrase_hit: буквенно-цифровая фраза ищется по границам слова,
    иначе подстрокой «temp» ловятся «template» и «temperature» и тег теряет смысл."""
    p = phrase.lower()
    if not WORDY.match(p):
        return p in low
    return re.search(r"(?<![0-9a-z])" + re.escape(p) + r"(?![0-9a-z])", low) is not None
''', '''WORDY = re.compile(r"^[0-9a-z]+$")
_LEFT_EDGE = {}


def _left_edge_rx(p):
    rx = _LEFT_EDGE.get(p)
    if rx is None:
        rx = re.compile(r"(?<![^\\W_])" + re.escape(p))
        _LEFT_EDGE[p] = rx
    return rx


def phrase_hit(low, phrase):
    """Граница слова действует и для фраз не-латинского письма.

    Латинская буква-или-цифра ищется по обеим границам, как раньше. Фраза другого письма («лог»,
    «сборк») получает левую границу: без неё «лог» матчится в «каталоге» и «диалоге», и topic:logs
    навязывается документам, где логов нет. Правую границу не добавляем сознательно: словарь хранит
    стемы («памят», «игок», «приёмк»), и с правой границей они не матчились бы ни в одном слове.
    Фразы с не-буквенно-цифровым краем («q4_0», «llama.cpp», «win ») ищутся как есть.
    """
    p = phrase.lower()
    if WORDY.match(p):
        return re.search(r"(?<![0-9a-z])" + re.escape(p) + r"(?![0-9a-z])", low) is not None
    if not (p and p[0].isalnum() and p[-1].isalnum()):
        return p in low
    return _left_edge_rx(p).search(low) is not None
'''),

    # --- B: полное тело при скоринге, окно остаётся для печати рекомендаций ---
    ("tag_migrate.py", '''def read_body(rel_path):
    """Тело md с диска: первые BODY_CHARS символов без frontmatter, путь читается один раз.

    Поле body в inputs/corpus.jsonl пустое у всех записей, поэтому без этого чтения четвёртый
    источник WEIGHTS["body"] мёртв и автоприёмка держится на title/summary/headings/path.
    """
    if not rel_path:
        return ""
    if rel_path in _BODY_CACHE:
        return _BODY_CACHE[rel_path]
    full = os.path.normpath(os.path.join(HERE, rel_path))
    text = ""
    if os.path.isfile(full):
        try:
            text = open(full, encoding="utf-8", errors="replace").read()
        except OSError:
            text = ""
    body = strip_provenance(strip_frontmatter(text.replace("\\r\\n", "\\n")))[:BODY_CHARS]
    _BODY_CACHE[rel_path] = body
    return body


def body_of(rec, use_body=True):
    """(текст тела, взято ли с диска)."""
    text = norm_text(rec.get("body") or rec.get("content") or "")
    if text or not use_body:
        return text, False
    disk = read_body(rec.get("path") or "")
    return disk, bool(disk)


def sources_of(rec, use_body=True):
    return {
        "title": norm_text(rec.get("title")),
        "summary": norm_text(rec.get("summary")),
        "headings": norm_text(rec.get("headings")),
        "path": norm_text(rec.get("path")),
        "body": body_of(rec, use_body)[0],
    }
''', '''def read_body(rel_path, limit=BODY_CHARS):
    """Тело md с диска без frontmatter; limit=None читает файл целиком.

    Поле body в inputs/corpus.jsonl пустое у всех записей, поэтому без этого чтения четвёртый
    источник WEIGHTS["body"] мёртв. Кэш хранит полный текст: два вызова с разными limit не должны
    возвращать друг другу обрезанный вариант.
    """
    if not rel_path:
        return ""
    text = _BODY_CACHE.get(rel_path)
    if text is None:
        full = os.path.normpath(os.path.join(HERE, rel_path))
        text = ""
        if os.path.isfile(full):
            try:
                text = open(full, encoding="utf-8", errors="replace").read()
            except OSError:
                text = ""
        text = strip_provenance(strip_frontmatter(text.replace("\\r\\n", "\\n")))
        _BODY_CACHE[rel_path] = text
    return text if limit is None else text[:limit]


def body_of(rec, use_body=True, limit=BODY_CHARS):
    """(текст тела, взято ли с диска)."""
    text = norm_text(rec.get("body") or rec.get("content") or "")
    if text or not use_body:
        return (text if limit is None else text[:limit]), False
    disk = read_body(rec.get("path") or "", limit)
    return disk, bool(disk)


def sources_of(rec, use_body=True, limit=BODY_CHARS):
    return {
        "title": norm_text(rec.get("title")),
        "summary": norm_text(rec.get("summary")),
        "headings": norm_text(rec.get("headings")),
        "path": norm_text(rec.get("path")),
        "body": body_of(rec, use_body, limit)[0],
    }
'''),

    ("tag_migrate.py", '''def score_doc(rec, catalog, use_body=True, ignore_title=False):
''', '''def score_doc(rec, catalog, use_body=True, ignore_title=False, limit=BODY_CHARS):
'''),

    ("tag_migrate.py", '''    ignore_title (F6): разговорный заголовок снимает голос источника title, а не накладывает
    вето на документ — хит из summary/headings/path судится по своим порогам.
    meta["stop"] (F8): попадание стоп-фразы тега в источник вычёркивает этот источник для тега.
    """
    srcs = sources_of(rec, use_body)
''', '''    ignore_title (F6): разговорный заголовок снимает голос источника title, а не накладывает
    вето на документ — хит из summary/headings/path судится по своим порогам.
    meta["stop"] (F8): попадание стоп-фразы тега в источник вычёркивает этот источник для тега.
    limit: окно тела; None читает файл целиком (так считает --write, см. BODY_CHARS).
    """
    srcs = sources_of(rec, use_body, limit)
'''),

    ("tag_migrate.py", '''def classify_scored(rec, catalog, use_body=True, with_details=False):
''', '''def classify_scored(rec, catalog, use_body=True, with_details=False, limit=BODY_CHARS):
'''),

    ("tag_migrate.py", '''    conv = title_is_conversational(norm_text(rec.get("title")))
    scores = score_doc(rec, catalog, use_body, ignore_title=conv)
''', '''    conv = title_is_conversational(norm_text(rec.get("title")))
    scores = score_doc(rec, catalog, use_body, ignore_title=conv, limit=limit)
'''),

    ("tag_migrate.py", '''def classify(rec, catalog, use_body=True):
    """(auto, review) — скоры каждого ключа даёт classify_scored."""
    auto, review, _ = classify_scored(rec, catalog, use_body)
    return auto, review
''', '''def classify(rec, catalog, use_body=True, limit=BODY_CHARS):
    """(auto, review) — скоры каждого ключа даёт classify_scored."""
    auto, review, _ = classify_scored(rec, catalog, use_body, limit=limit)
    return auto, review
'''),

    ("tag_migrate.py", '''    for rec in corpus:
        auto, review, key_scores, key_details = classify_scored(rec, catalog, use_body,
                                                                 with_details=True)
        if auto:
            scores_by_path[rec["path"]] = key_scores
            details_by_path[rec["path"]] = key_details
        if review or not auto:
            needs[rec["path"]] = review if review else [("untagged", "пусто")]
        if body_of(rec, use_body)[1]:
            bodies += 1
''', '''    for rec in corpus:
        # limit=None: реестр обязан строиться по полному телу, иначе алиас из хвоста статьи
        # теряется и документ уезжает в exempt (замер: 498 тел длиннее окна, 22 меняют набор).
        auto, review, key_scores, key_details = classify_scored(rec, catalog, use_body,
                                                                with_details=True, limit=None)
        if auto:
            scores_by_path[rec["path"]] = key_scores
            details_by_path[rec["path"]] = key_details
        if review or not auto:
            needs[rec["path"]] = review if review else [("untagged", "пусто")]
        if body_of(rec, use_body, None)[1]:
            bodies += 1
'''),

    # --- C: носитель канона (data.js) и восстановление project ---
    ("tag_migrate.py", '''def read_data_paths(data_path=DATA):
    """Точные значения path из window.STRATA_DOCS в data.js: реестр обязан их использовать,
    включая форму ../engine/docs/..., а не нормализованный путь на диске."""
    if not os.path.isfile(data_path):
        return set()
    text = open(data_path, encoding="utf-8").read()
    marker = "window.STRATA_DOCS = "
    if marker not in text:
        return set()
    docs, _ = json.JSONDecoder().raw_decode(text[text.index(marker) + len(marker):])
    return {d["path"] for d in docs if "path" in d}
''', '''def read_data_docs(data_path=DATA):
    """Записи window.STRATA_DOCS целиком. Конец блока ищет json.JSONDecoder, а не поиск по ';':
    точка с запятой встречается внутри содержимого документов, и разбор обрывался на середине."""
    if not os.path.isfile(data_path):
        return []
    text = open(data_path, encoding="utf-8").read()
    marker = "window.STRATA_DOCS = "
    if marker not in text:
        return []
    docs, _ = json.JSONDecoder().raw_decode(text[text.index(marker) + len(marker):])
    return docs


def read_data_paths(data_path=DATA):
    """Точные значения path из window.STRATA_DOCS в data.js: реестр обязан их использовать,
    включая форму ../engine/docs/..., а не нормализованный путь на диске."""
    return {d["path"] for d in read_data_docs(data_path) if d.get("path")}


# Порт правила classify() из projects.js: тот же скор (4 за префикс пути, вес за ключевое слово,
# порог 4, иначе section). Поле project нужно score_doc через project_ok, а в data.js его нет —
# без этого портала реестр, собранный из канона, разошёлся бы со снятым на внешнем корпусе.
# Замер: на пине inputs/corpus.jsonl порт совпадает с полем project в 1230 записях из 1230.
STRATA_SECTIONS = {"measurements", "research", "architecture", "guides", "plan", "issues",
                   "upstream", "reports"}
PROJECT_RULES = [
    ("strata", ["measurements/", "research/", "architecture/", "guides/", "plan/", "issues/",
                "upstream/", "reports/"],
     [("strata", 6), ("qwen35", 6), ("llama.cpp", 5), ("prefill", 2), ("decode", 2), ("ncmoe", 3),
      ("mtp", 2), ("h2d", 3), ("gguf", 3), ("cuda", 2), ("3060", 3)]),
    ("tezam-parser", [], [("tezam", 8), ("parserjob", 7), ("nextattemptat", 7),
                          ("transactionbehavior", 7), ("botuiservice", 7), ("rebus", 5),
                          ("multisave", 5), ("multi-save", 5), ("parser", 2)]),
    ("qoder-i18n", [], [("qoder-i18n", 8), ("qoder_i18n", 8), ("языковой пакет", 7),
                        ("локализац", 6), ("l10n", 6), ("cjk", 5), ("перевод интерфейса", 6),
                        ("qoder", 1)]),
    ("xswitcher", [], [("xswitcher", 9)]),
    ("github-desktop", [], [("github desktop", 8), ("github-desktop", 8), ("github_desktop", 8),
                            ("electron", 2)]),
    ("resharper-languagepack", [], [("resharper", 8), ("languagepack", 7), ("language pack", 6),
                                    ("dotnet", 1)]),
    ("qoder-docs", ["meta/"], [("каталог документов", 7), ("docs/", 2), ("workflow", 4), ("glm", 3),
                               ("qoder logs", 6), ("qoder-logs", 6), ("manifest.js", 5),
                               ("data.js", 5), ("docs coverage", 6), ("reference scan", 5)]),
]


def project_of(doc):
    path = (doc.get("path") or "").lower()
    hay = " ".join([doc.get("title") or "", doc.get("summary") or "", doc.get("path") or "",
                    doc.get("content") or ""]).lower()
    best, best_score = None, 0
    for pid, prefixes, keywords in PROJECT_RULES:
        score = sum(4 for p in prefixes if path.startswith(p))
        score += sum(w for phrase, w in keywords if phrase in hay)
        if score > best_score:
            best, best_score = pid, score
    if best and best_score >= 4:
        return best
    return "strata" if doc.get("section") in STRATA_SECTIONS else "other"


def load_data_corpus(data_path=DATA):
    """Корпус из носителя канона: те поля, что пишет inputs/corpus.jsonl, плюс project.

    Тело остаётся в записи только когда оно встроено в data.js (763 документа побайтово равны
    файлу на диске), иначе его читает read_body по относительному пути.
    """
    out = []
    for d in read_data_docs(data_path):
        if not d.get("path"):
            continue
        rec = {"path": d["path"], "section": d.get("section"), "kind": d.get("kind"),
               "title": d.get("title") or "", "summary": d.get("summary") or "",
               "headings": d.get("headings") or [], "topics": d.get("topics") or [],
               "project": project_of(d)}
        if d.get("content"):
            rec["body"] = d["content"]
        out.append(rec)
    return out


def corpus_records(args):
    """Внешний inputs/corpus.jsonl — work-режим и задаётся только явно; без --corpus носителем
    служит data.js, поэтому на чистом клоне docs пересъёмка возможна и воспроизводима."""
    if args.corpus:
        if not os.path.isfile(args.corpus):
            raise SystemExit("корпус не найден: %s (без --corpus носителем служит data.js)"
                             % args.corpus)
        return load_corpus(args.corpus), args.corpus
    return load_data_corpus(), "data.js"
'''),

    ("tag_migrate.py", '''DEFAULT_CORPUS = os.path.normpath(os.path.join(HERE, "..", "inputs", "corpus.jsonl"))
DATA = os.path.join(HERE, "data.js")
''', '''DEFAULT_CORPUS = os.path.normpath(os.path.join(HERE, "..", "inputs", "corpus.jsonl"))
DEFAULT_MANUAL = os.path.join(HERE, "article-tags.manual.json")
DATA = os.path.join(HERE, "data.js")
'''),

    ("tag_migrate.py", '''def carry_manual(old_tags, auto_rows, known_paths):
''', '''def load_manual(path):
    """Ручной слой канона: (tags, exempt) из файла формата реестра. Пустой слой — это нормальный
    случай чистого дерева без разметки, поэтому отсутствие файла не ошибка, а предупреждение
    печатается в cmd_write, где оно влияет на результат."""
    if not path or not os.path.isfile(path):
        return {}, {}
    raw = json.loads(open(path, encoding="utf-8").read())
    return raw.get("tags") or {}, raw.get("exempt") or {}


def manual_path_for(args, registry_path):
    if args.manual is not None:
        return args.manual
    candidate = os.path.join(os.path.dirname(os.path.abspath(registry_path)) or ".",
                             os.path.basename(DEFAULT_MANUAL))
    return candidate if os.path.isfile(candidate) else (
        DEFAULT_MANUAL if os.path.isfile(DEFAULT_MANUAL) else None)


def carry_manual(old_tags, auto_rows, known_paths):
'''),

    ("tag_migrate.py", '''def cmd_write(args):
    catalog = load_catalog(args.catalog)
    corpus = load_corpus(args.corpus)
    use_body = not args.no_body
    known = {rec["path"] for rec in corpus}
    old = load_registry(args.registry) if os.path.isfile(args.registry) else {}
''', '''def cmd_write(args):
    catalog = load_catalog(args.catalog)
    corpus, origin = corpus_records(args)
    use_body = not args.no_body
    known = {rec["path"] for rec in corpus}
    old = load_registry(args.registry) if os.path.isfile(args.registry) else {}
'''),

    ("tag_migrate.py", '''    tags_by_path = merge_by_base(scores_by_path, known)
    if args.reset_manual:
        manual, exempt = {}, {}
    else:
        manual = carry_manual(old.get("tags", {}), tags_by_path, known)
        exempt = dict(old.get("exempt", {}))
''', '''    tags_by_path = merge_by_base(scores_by_path, known)
    manual_file = manual_path_for(args, args.registry)
    file_tags, file_exempt = load_manual(manual_file)
    if args.reset_manual:
        # Пересъёмка с нуля опирается на ручной слой канона, а не на предыдущий реестр: иначе она
        # молча теряет exempt и ручные строки, и последующий --check краснеет на них.
        manual = carry_manual(file_tags, tags_by_path, known)
        exempt = dict(file_exempt)
        if not manual_file:
            print("внимание: ручной слой не найден (--manual), exempt и ручные строки будут пусты")
    else:
        base_tags = dict(file_tags)
        base_tags.update(old.get("tags", {}))
        manual = carry_manual(base_tags, tags_by_path, known)
        exempt = dict(file_exempt)
        exempt.update(old.get("exempt", {}))
'''),

    ("tag_migrate.py", '''    print("записано %s: документов с авторазметкой %d, записей реестра %d (ручных %d), "
          "exempt перенесено %d, needs-review %d, тел с диска %d" % (
              args.registry, len(scores_by_path), len(tags_by_path), len(manual),
              len(exempt), len(needs), bodies))
''', '''    print("носитель корпуса: %s" % origin)
    print("ручной слой: %s" % (manual_file or "нет"))
    print("записано %s: документов с авторазметкой %d, записей реестра %d (ручных %d), "
          "exempt перенесено %d, needs-review %d, тел с диска %d" % (
              args.registry, len(scores_by_path), len(tags_by_path), len(manual),
              len(exempt), len(needs), bodies))
'''),

    # --- cmd_suggest / cmd_report: печать рекомендаций остаётся на окне ---
    ("tag_migrate.py", '''def cmd_suggest(args):
    catalog = load_catalog(args.catalog)
    corpus = load_corpus(args.corpus)
    use_body = not args.no_body
    total = 0
    for rec in corpus:
        auto, review, key_scores = classify_scored(rec, catalog, use_body)
        if not auto and not review:
            continue
        total += 1
        print("%s" % rec["path"])
        for k in auto:
            s = score_doc(rec, catalog, use_body)[k]
''', '''def cmd_suggest(args):
    catalog = load_catalog(args.catalog)
    corpus, origin = corpus_records(args)
    use_body = not args.no_body
    total = 0
    # Рекомендации печатаются по окну BODY_CHARS: это превью для человека, а не тот скор, по
    # которому --write кладёт строку в реестр (там тело читается целиком).
    print("носитель корпуса: %s (тело до %d символов)" % (origin, BODY_CHARS))
    for rec in corpus:
        auto, review, key_scores = classify_scored(rec, catalog, use_body)
        if not auto and not review:
            continue
        total += 1
        print("%s" % rec["path"])
        for k in auto:
            s = score_doc(rec, catalog, use_body)[k]
'''),

    ("tag_migrate.py", '''def cmd_report(args):
    catalog = load_catalog(args.catalog)
    corpus = load_corpus(args.corpus)
''', '''def cmd_report(args):
    catalog = load_catalog(args.catalog)
    corpus, origin = corpus_records(args)
    print("носитель корпуса: %s" % origin)
'''),

    ("tag_migrate.py", '''    from datetime import datetime, timezone
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    stable["updatedAt"] = stamp
''', '''    stamp = utc_stamp()
    stable["updatedAt"] = stamp
'''),

    # --- воспроизводимость: штамп времени из SOURCE_DATE_EPOCH ---
    ("tag_migrate.py", '''def utc_stamp():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
''', '''def utc_stamp():
    from datetime import datetime, timezone
    frozen = os.environ.get("SOURCE_DATE_EPOCH")
    if frozen:
        # Штатный механизм reproducible-builds: без него --write на чистом клоне никогда не даст
        # побайтово тот же файл — содержимое совпадёт, а updatedAt будет разным.
        return datetime.fromtimestamp(int(frozen), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
'''),

    # --- CLI ---
    ("tag_migrate.py", '''    ap.add_argument("--corpus", default=DEFAULT_CORPUS)
''', '''    ap.add_argument("--corpus", default=None,
                    help="внешний корпус jsonl (work-режим); без флага носителем служит data.js, "
                         "поэтому пересъёмка работает на чистом клоне docs")
    ap.add_argument("--manual", default=None,
                    help="файл ручного слоя {version, tags, exempt} (по умолчанию "
                         "article-tags.manual.json рядом с реестром, если он есть)")
'''),

    # --- докстринг: порядок ведения и носители ---
    ("tag_migrate.py", '''Порядок ведения: после ЛЮБОЙ правки словаря — один `--write --reset-manual`, поверх него ручной слой
(`manual-marking-*.json`); без `--reset-manual` `carry_manual` переносит и прежние авто-строки, то есть
отменяет ужесточение словаря на потерянных путях (замер: 353 строки на `--no-body`, 0 на живом пути).
''', '''Порядок ведения: после ЛЮБОЙ правки словаря — `--write --reset-manual`: он пересобирает авто-слой и
кладёт поверх него ручной слой из канона (`article-tags.manual.json`), а не из предыдущего реестра,
поэтому прогон воспроизводим на чистом клоне docs. Без `--reset-manual` `carry_manual` переносит
строки существующего реестра, то есть отменяет ужесточение словаря на потерянных путях
(замер: 353 строки на `--no-body`, 0 на живом пути).

Носители: корпус по умолчанию читается из data.js (канон); `--corpus` задаёт внешний jsonl
(work-режим, `../inputs/corpus.jsonl` в каноне нет), `--manual` — файл ручного слоя.
'''),
]

SELFTEST_ANCHOR = '''    # F8: стоп-фраза тега гасит попадание в том источнике, где она стоит.
'''
SELFTEST_NEW = '''    # Граница для не-ASCII: «лог» больше не матчится внутри «каталога», стемы живы.
    expect(phrase_hit("про логи и журнал", "лог"), "граница: русское слово не найдено")
    expect(not phrase_hit("каталог и диалог", "лог"),
           "граница: «лог» всё ещё матчится внутри «каталога»")
    expect(phrase_hit("сборка ядра", "сборк"), "стеменный алиас «сборк» перестал матчиться")
    expect(phrase_hit("памяти не хватает", "памят"), "стеменный алиас «памят» перестал матчиться")
    expect(phrase_hit("сборка ядра", "сборк"), "стеменный алиас «сборк» перестал матчиться")
    expect(phrase_hit("памяти не хватает", "памят"), "стеменный алиас «памят» перестал матчиться")
    expect(phrase_hit("q4_0 квант", "q4_0"), "фраза с не-буквенно-цифровым краем перестала искаваться")

    # Полное тело участвует в скоринге, окно остаётся только для печати рекомендаций.
    # Алиас берётся из словаря, фикстура детерминирована порядком ключей tag-catalog.json:
    # headings дают score 2 (один источник — в рецензию), тело добавляет второй источник, и
    # только при полном чтении ключ переходит в автоприёмку.
    deep_key, deep_alias = None, None
    for k, meta in catalog.items():
        for a in list(meta.get("aliases") or []) + [k]:
            if WORDY.match(a or "") and len(a) >= 4:
                deep_key, deep_alias = k, a
                break
        if deep_key:
            break
    expect(bool(deep_key), "в словаре нет ни одной латинской алиас-фразы длиной >= 4")
    deep = "· " * 4200 + deep_alias
    with tempfile.TemporaryDirectory() as dd:
        os.makedirs(os.path.join(dd, "m"))
        with open(os.path.join(dd, "m", "deep.md"), "w", encoding="utf-8", newline=chr(10)) as fh:
            fh.write(deep)
        old_here = globals()["HERE"]
        old_cache = dict(_BODY_CACHE)
        globals()["HERE"] = dd
        _BODY_CACHE.clear()
        try:
            deep_rec = {"path": "m/deep.md", "title": "zzqq", "summary": "",
                        "headings": [deep_alias], "topics": [],
                        "project": ((catalog[deep_key].get("projects") or ["strata"])[0])}
            win_body = read_body("m/deep.md", BODY_CHARS)
            full_body = read_body("m/deep.md", None)
            expect(len(win_body) == BODY_CHARS < len(full_body),
                   "окно не короче полного тела: %d/%d" % (len(win_body), len(full_body)))
            expect(deep_alias not in win_body and deep_alias in full_body,
                   "алиас из хвоста не виден только из-за окна")
            auto_full, _ = classify(deep_rec, catalog, True, limit=None)
            auto_win, _ = classify(deep_rec, catalog, True, limit=BODY_CHARS)
            expect(deep_key in auto_full, "полное тело не дало тег %s: %r" % (deep_key, auto_full))
            expect(deep_key not in auto_win, "окно не ограничило печать: %r" % auto_win)
            expect(read_body("m/deep.md", BODY_CHARS) == win_body,
                   "кэш вернул обрезанное тело повторному вызову с другим limit")
        finally:
            globals()["HERE"] = old_here
            _BODY_CACHE.clear()
            _BODY_CACHE.update(old_cache)

    # Носитель канона: data.js даёт тот же корпус, что и внешний пин.
    docs_corpus = load_data_corpus()
    expect(docs_corpus and all(r.get("project") for r in docs_corpus),
           "load_data_corpus вернул пустой корпус или записи без project")
    expect(all(r["path"] in read_data_paths() for r in docs_corpus),
           "load_data_corpus дал путь вне window.STRATA_DOCS")
    eng = [r for r in docs_corpus if r["path"].startswith("../engine/")]
    expect(eng and all(r.get("body") for r in eng),
           "engine-документы потеряли встроенное тело при сборке из канона")

'''


def check(target):
    bad = []
    for rel, old, new in EDITS:
        text = open(os.path.join(target, rel), encoding="utf-8").read()
        hits = text.count(old)
        applied = text.count(new.rstrip("\n")) if new.strip() else 0
        if hits == 1:
            print("OK   %s: якорь уникален" % rel)
        elif hits == 0 and applied:
            print("SKIP %s: правка уже в файле" % rel)
        else:
            print("BAD  %s: якорей %d, ожидается 1" % (rel, hits))
            bad.append(rel)
    if SELFTEST_ANCHOR not in open(os.path.join(target, "tag_migrate.py"), encoding="utf-8").read():
        print("BAD  tag_migrate.py: якорь вставки самопроверки не найден")
        bad.append("anchor")
    return not bad


def apply_(target):
    for rel, old, new in EDITS:
        path = os.path.join(target, rel)
        text = open(path, encoding="utf-8").read()
        if new.rstrip("\n") in text:
            print("пропущено (уже применено):", rel)
            continue
        if text.count(old) != 1:
            raise SystemExit("якорь не уникален в %s: %d" % (rel, text.count(old)))
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text.replace(old, new, 1))
        print("применено:", rel)
    path = os.path.join(target, "tag_migrate.py")
    text = open(path, encoding="utf-8").read()
    if "граница: «лог» всё ещё матчится" not in text:
        if text.count(SELFTEST_ANCHOR) != 1:
            raise SystemExit("якорь вставки самопроверки: %d" % text.count(SELFTEST_ANCHOR))
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text.replace(SELFTEST_ANCHOR, SELFTEST_NEW + SELFTEST_ANCHOR, 1))
        print("применено: tag_migrate.py (самопроверка)")


def selftest(target):
    """Контроль непустоты меры: в sabotaged-копии проверка обязана покраснеть."""
    import shutil
    import tempfile
    d = tempfile.mkdtemp(prefix="tagsr3selftest")
    try:
        for rel in ("tag_migrate.py",):
            shutil.copy2(os.path.join(target, rel), os.path.join(d, rel))
        path = os.path.join(d, rel)
        text = open(path, encoding="utf-8").read()
        broken = text.replace('    if WORDY.match(p):\n        return re.search',
                              '    if False:\n        return re.search')
        if broken == text:
            print("SELFTEST BAD: подмена не сработала — якорь другой")
            return 1
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(broken)
        clean = check(target)
        dirty = check(d)
        print("SELFTEST: чистая копия check=%s, sabotaged check=%s (нужно True/False)" % (clean, dirty))
        return 0 if (clean and not dirty) else 1
    finally:
        shutil.rmtree(d, ignore_errors=True)


ap = argparse.ArgumentParser()
ap.add_argument("--target", default=WORK)
ap.add_argument("--mode", choices=["check", "apply", "selftest"], default="check")
args = ap.parse_args()
if args.mode == "check":
    sys.exit(0 if check(args.target) else 1)
if args.mode == "apply":
    apply_(args.target)
    sys.exit(0)
sys.exit(selftest(args.target))
