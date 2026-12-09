#!/usr/bin/env python3
"""Снимок корпуса docs для миграции тегов (#80).

Зачем: H проектирует словарь тегов по фактическому содержимому, а не по памяти. Мера читает
data.js штатным парсером сборки и печатает три вещи: построчный дамп документов, сводку разделов
и меру утечки текущей эвристики (сколько документов цепляет каждый общий тег и в скольких
проектах он появляется).

Запуск:
    python -X utf8 glm/scripts/dump_docs_corpus_2026-11-30.py --out <каталог>
    python -X utf8 glm/scripts/dump_docs_corpus_2026-11-30.py --selftest
"""
import argparse
import collections
import json
import os
import re
import sys

DOCS = r"C:/Projects/Strata-3060Ti/docs"
sys.path.insert(0, DOCS)
import build_manifest  # noqa: E402  штатный читатель data.js

# Эвристика из projects.js: тег -> контрольные фразы. Скопирована ровно в том виде, в каком
# работает в витрине, чтобы мера показывала фактическое поведение, а не желаемое.
ARTICLE_TAGS = [
    ("cuda", ["cuda", "kernel", "ядро"]),
    ("gguf", ["gguf", "квант", "quant"]),
    ("mtp", ["mtp", "draft", "черновик"]),
    ("kv", ["kv", "кэш префикса", "prefix cache"]),
    ("h2d", ["h2d", "host to device", "эксперт"]),
    ("windows", ["windows", "win32", "powershell", "pwsh"]),
    ("docker", ["docker", "compose", "контейнер"]),
    ("dotnet", [".net", "dotnet", "c#", "csharp"]),
    ("python", ["python", "pytest", "unittest"]),
    ("git", ["git", "commit", "branch", "worktree"]),
    ("workflow", ["workflow", "a/h/n", "state-machine"]),
    ("logs", ["log", "logs", "журнал", "журналы", "логи"]),
    ("localization", ["локализация", "локализации", "локализацию", "l10n", "i18n", "перевод"]),
    ("ui", ["ui", "интерфейс", "frontend", "фронтенд"]),
    ("tests", ["test", "tests", "тест", "тесты", "ctest"]),
    ("performance", ["performance", "производительность", "производительности", "benchmark", "бенчмарк"]),
    ("memory", ["memory", "память", "памяти", "vram", "ram", "oom"]),
    ("architecture", ["architecture", "архитектура", "архитектуры", "архитектурный", "diagram", "схема", "схемы"]),
]

# Порт правила classify() из projects.js: тот же скор (4 за префикс пути, вес за ключевое слово,
# порог 4), иначе столбец проекта в отчёте расходился бы с витриной.
STRATA_SECTIONS = {"measurements", "research", "architecture", "guides", "plan", "issues", "upstream", "reports"}
PROJECTS = [
    ("strata", ["measurements/", "research/", "architecture/", "guides/", "plan/", "issues/", "upstream/", "reports/"],
     [("strata", 6), ("qwen35", 6), ("llama.cpp", 5), ("prefill", 2), ("decode", 2), ("ncmoe", 3), ("mtp", 2),
      ("h2d", 3), ("gguf", 3), ("cuda", 2), ("3060", 3)]),
    ("tezam-parser", [], [("tezam", 8), ("parserjob", 7), ("nextattemptat", 7), ("transactionbehavior", 7),
     ("botuiservice", 7), ("rebus", 5), ("multisave", 5), ("multi-save", 5), ("parser", 2)]),
    ("qoder-i18n", [], [("qoder-i18n", 8), ("qoder_i18n", 8), ("языковой пакет", 7), ("локализац", 6),
     ("l10n", 6), ("cjk", 5), ("перевод интерфейса", 6), ("qoder", 1)]),
    ("xswitcher", [], [("xswitcher", 9)]),
    ("github-desktop", [], [("github desktop", 8), ("github-desktop", 8), ("github_desktop", 8), ("electron", 2)]),
    ("resharper-languagepack", [], [("resharper", 8), ("languagepack", 7), ("language pack", 6), ("dotnet", 1)]),
    ("qoder-docs", ["meta/"], [("каталог документов", 7), ("docs/", 2), ("workflow", 4), ("glm", 3),
     ("qoder logs", 6), ("qoder-logs", 6), ("manifest.js", 5), ("data.js", 5), ("docs coverage", 6), ("reference scan", 5)]),
]


def text_of(doc):
    return " ".join([doc.get("title") or "", doc.get("summary") or "", doc.get("path") or "",
                     doc.get("content") or ""]).lower()


def project_of(doc, text=None):
    path = (doc.get("path") or "").lower()
    hay = text_of(doc) if text is None else text
    best, best_score = None, 0
    for pid, prefixes, keywords in PROJECTS:
        score = sum(4 for p in prefixes if path.startswith(p))
        score += sum(w for phrase, w in keywords if phrase in hay)
        if score > best_score:
            best, best_score = pid, score
    if best and best_score >= 4:
        return best
    return "strata" if doc.get("section") in STRATA_SECTIONS else "other"

WORD = re.compile(r"[A-Za-z][A-Za-z0-9_.+-]{2,}|[А-Яа-яЁё][А-Яа-яЁё\-]{3,}")


def phrase_hit(low, phrase):
    """Копия phraseHit из projects.js: буквенно-цифровая фраза ищется по границам слова."""
    p = phrase.lower()
    if not re.match(r"^[0-9a-zа-яё]+$", p, re.I):
        return p in low
    return re.search(r"(?<![0-9a-zа-яё])" + re.escape(p) + r"(?![0-9a-zа-яё])", low, re.I) is not None


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=False)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)

    docs = build_manifest.read_data("STRATA_DOCS") or []
    if args.selftest:
        assert docs, "selftest: data.js пуст"
        assert phrase_hit("a cuda kernel", "cuda") and not phrase_hit("nocudax", "cuda")
        assert project_of({"path": "measurements/x.md", "title": "", "summary": ""}) == "strata"
        assert project_of({"path": "archive/tezam-parser.md", "title": "Tezam", "summary": ""}) == "tezam-parser"
        assert project_of({"path": "imported/z.md", "title": "", "summary": ""}) == "other"
        # Контроль на fixture из tests/test_projects.js: архивный Tezam с упоминанием Strata CUDA
        # обязан уйти в tezam-parser, а measurements/b.md с «Strata» — в strata.
        assert project_of({"path": "archive/tezam.md", "title": "Tezam.Parser", "summary": "ParserJob",
                           "section": "archive",
                           "content": "Tezam ParserJob NextAttemptAt Strata CUDA"}) == "tezam-parser"
        assert project_of({"path": "measurements/b.md", "title": "Strata CUDA second", "summary": "CUDA",
                           "section": "measurements", "content": "CUDA"}) == "strata"
        print("SELFTEST PASS docs=%d" % len(docs))
        return 0
    if not args.out:
        print("Нужен --out <каталог> (или --selftest).")
        return 2
    if not docs:
        print("SELFTEST FAILED: data.js пуст — проверка не состоялась")
        return 2
    os.makedirs(args.out, exist_ok=True)

    with_body = [d for d in docs if d.get("content")]
    for d in docs:
        d["_p"] = project_of(d)
    # 1. Построчный дамп: всё, кроме полного тела (тело H читает с диска в своей копии).
    dump_path = os.path.join(args.out, "corpus.jsonl")
    with open(dump_path, "w", encoding="utf-8", newline="\n") as f:
        for d in docs:
            row = {k: d.get(k) for k in ("path", "section", "kind", "date", "lines", "bytes",
                                         "title", "summary", "topics")}
            row["project"] = d["_p"]
            row["headings"] = (d.get("headings") or [])[:12]
            row["hasBody"] = bool(d.get("content"))
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    # 2. Утечка текущей эвристики: число документов и число затронутых проектов на каждый тег.
    stat = collections.Counter()
    spread = collections.defaultdict(collections.Counter)
    for d in docs:
        hay = text_of(d)
        low = hay
        pr = d["_p"] = project_of(d, hay)
        for key, checks in ARTICLE_TAGS:
            if any(phrase_hit(low, p) for p in checks):
                stat[key] += 1
                spread[key][pr] += 1
    sections = collections.Counter(d.get("section") or "other" for d in docs)
    projects = collections.Counter(d["_p"] for d in docs)
    toks = collections.Counter()
    for d in docs:
        toks.update(t.lower() for t in WORD.findall((d.get("title") or "")))

    lines = []
    lines.append("# Снимок корпуса docs (мера снята 2026-11-30)\n")
    lines.append("- документов в data.js: %d, с встроенным телом: %d" % (len(docs), len(with_body)))
    lines.append("- без topics: %d" % sum(1 for d in docs if not d.get("topics")))
    lines.append("- проектов (эвристика путей/ключей, витрина считает свою): %s" %
                 ", ".join("%s=%d" % kv for kv in projects.most_common()))
    lines.append("- разделы: %s" % ", ".join("%s=%d" % kv for kv in sections.most_common()))
    lines.append("\n## Утечка общих тегов в текущей эвристике\n")
    lines.append("| тег | документов | доля | проектов затронуто | самый частый проект |")
    lines.append("| --- | --- | --- | --- | --- |")
    for key, n in stat.most_common():
        prs = spread[key]
        top = prs.most_common(1)[0]
        lines.append("| %s | %d | %.1f%% | %d | %s (%d) |" %
                     (key, n, 100.0 * n / len(docs), len(prs), top[0], top[1]))
    lines.append("\n## Топ-120 токенов заголовков\n")
    lines.append(", ".join("%s(%d)" % kv for kv in toks.most_common(120)))
    stat_path = os.path.join(args.out, "corpus-stats.md")
    with open(stat_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")

    freq_path = os.path.join(args.out, "title-tokens.json")
    with open(freq_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(toks.most_common(400), f, ensure_ascii=False, indent=1)

    for name in ("corpus.jsonl", "corpus-stats.md", "title-tokens.json"):
        p = os.path.join(args.out, name)
        print("%s: %d байт" % (p, os.path.getsize(p)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
