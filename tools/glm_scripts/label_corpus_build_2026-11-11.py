#!/usr/bin/env python3
"""Строитель эталонного корпуса для `inbox_autopilot.py --labelcheck` (план §2.5, шаг d).

    python -X utf8 glm/scripts/label_corpus_build_2026-11-11.py

Метки проставлены человеком по дампу содержания (`label-corpus-dump.txt` + карта тела каждого
сомнительного сегмента), а НЕ сняты с вывода классификатора: иначе `--labelcheck` мерил бы
самого себя. Префиксы id здесь шестисимвольные (так их видно в дампе), а в корпус попадают
полные 16-символьные; неоднозначный или отсутствующий префикс — падение сборки, а не молчаливый
пропуск: пропущенный сегмент раздул бы «долю угадывания».

Поле `name` берётся из фактического имени съёмного файла, а не из метки: именно по нему
`--labelcheck` считает мусорные имена вида `…md-0001.md`.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, r"C:\Projects\Strata-3060Ti\docs")
import inbox_autopilot as ap  # noqa: E402

OUT = Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-11_session\label-corpus.json")

# id6: (секция, теги, язык, почему)
LABELS = {
    "2d2433": ("harness", [], "ru",
               "ребейз и сверка README с коммитами: инструментальная работа, не замер"),
    "bc4ad5": ("upstream", ["upstream"], "ru",
               "план перевода патчей Страты в апстрим llama.cpp, таблица затронутых файлов"),
    "94a5c3": ("research", ["speed", "chunking", "memory"], "ru",
               "разбор кернелов: волны SM, синктредсы на токен, приоритеты по цене/эффекту"),
    "fd7243": ("reports", [], "ru",
               "полный отчёт о проделанной работе и разметка репозиториев проекта"),
    "638575": ("scripts", ["memory"], "ru",
               "правка конфигов путей моделей и батников, тесты гейта"),
    "802605": ("issues", ["upstream", "determinism"], "ru",
               "разбор таблицы issues апстрима и #4059 детерминизма при temp=0"),
    "8ecb72": ("imported", [], "ru",
               "реплика о языке рассуждений: артефакта нет"),
    "8d7e80": ("research", ["longctx"], "en",
               "разбор механизма компакции границы диалога из чужого PR"),
    "43893a": ("imported", [], "ru",
               "реплика «сделай общий план»: артефакта нет"),
    "be5f4d": ("research", ["experts"], "ru",
               "разбор ggml-backend и ggml-cuda: копирования, стримы, маршрут квантов"),
    "cc36a3": ("issues", ["memory", "upstream"], "ru",
               "фиксы подсказок старта и приёма запросов, тесты serve"),
    "0791c4": ("research", ["memory", "upstream"], "en",
               "маршрутизация с упором в residency, флаг приоритета, ссылки на issues апстрима"),
    "51940d": ("measurements", ["experts", "memory", "speed"], "ru",
               "замеры кэша экспертов: доли top-16, MiB, прогон master"),
    "624a39": ("harness", [], "ru",
               "AIDA64 как средство съёмки показаний"),
    "376987": ("imported", [], "ru",
               "вопрос про кривую без содержания"),
    "1e12c6": ("imported", [], "ru",
               "вопрос про файл плана"),
    "4a4d4f": ("imported", [], "ru",
               "реплика про индикатор шагов"),
    "b4d367": ("upstream", ["upstream"], "ru",
               "подготовка текста PR-2 и переоформление коммитов ветки"),
    "2dbecc": ("upstream", ["upstream", "experts"], "ru",
               "этапы отдельными ветками апстрима: трассировка, перекрытие, кэш экспертов"),
    "4d26ed": ("research", ["mtp"], "ru",
               "разбор metadata-ключа черновиков MTP в движке"),
    "2fa22d": ("research", ["experts", "upstream"], "ru",
               "аргументы: поддерживает ли llama архитектуру с черновыми слоями"),
    "a33319": ("harness", [], "ru",
               "порядок с интерпретаторами: одна точка истины"),
    "adcdf3": ("imported", [], "n/a",
               "сегмент только из пути вложения: прозы нет"),
    "8c7fb9": ("imported", [], "ru",
               "реплика «ещё занята»"),
    "6bcd1f": ("imported", [], "ru",
               "реплика про фоновые ожидания"),
    "21a252": ("harness", [], "ru",
               "ребейз коммитов ради соответствия README"),
    "22c1b4": ("upstream", ["upstream"], "en",
               "разбор серверных инструментов и их безопасности в апстриме"),
    "fe5441": ("imported", [], "ru",
               "короткий вопрос про форк"),
    "38faa0": ("imported", [], "n/a",
               "без букв: язык не определим"),
    "a23b46": ("imported", [], "ru", "реплика «продолжай»"),
    "8373f2": ("imported", [], "ru", "обрывок «по скорости»"),
    "bb00e1": ("imported", [], "ru", "реплика «остановись на 64»"),
    "1b3d83": ("imported", [], "ru", "обрывок «старая без цензуры»"),
    "a29082": ("imported", [], "ru", "реплика «и продолжай работу»"),
    "9dadd5": ("imported", [], "ru", "обрывок «она сейчас работает»"),
    "253bdd": ("imported", [], "ru", "реплика про уход спать"),
    "a30de9": ("imported", [], "ru", "обещание освободить место на диске"),
    "afe1e6": ("imported", [], "ru", "короткий вопрос про поддержку"),
    "46ab29": ("imported", [], "ru", "реплика «делай перенос на ssd»"),
    "141199": ("imported", [], "ru", "реплика про экономию памяти"),
}


def main():
    root = ap.Root()
    entries = list(ap.iter_inbox(root))
    rules = ap.load_rules(root)
    allowed = ap.allowed_sections(root)
    topic_defs = ap.topics_of()
    topics = {t["key"] for t in topic_defs if t.get("key")}
    for e in entries:
        ap.classify(e, rules, allowed, topic_defs, ap.MIN_CONFIDENCE)

    corpus, errors = [], []
    by_prefix = {}
    for e in entries:
        by_prefix.setdefault(e["id"][:6], []).append(e)
    for id6, (section, tags, lang, why) in sorted(LABELS.items()):
        hits = by_prefix.get(id6) or []
        if len(hits) != 1:
            errors.append("префикс %s: %d совпадений (нужно ровно 1)" % (id6, len(hits)))
            continue
        e = hits[0]
        if section not in allowed:
            errors.append("префикс %s: секция %s вне допустимых" % (id6, section))
            continue
        for t in tags:
            if t not in topics:
                errors.append("префикс %s: тег %s не среди тем манифеста" % (id6, t))
        corpus.append({"id": e["id"], "name": e["src"], "section": section,
                       "tags": tags, "lang": lang, "why": why})
    if errors:
        print("СБОРКА КОРПУСА УПАЛА:")
        for m in errors:
            print("  %s" % m)
        return 1
    if len(corpus) != len(LABELS):
        print("размечено %d, expected %d" % (len(corpus), len(LABELS)))
        return 1
    OUT.write_text(json.dumps(corpus, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8", newline="\n")
    dist = {}
    for c in corpus:
        dist[c["section"]] = dist.get(c["section"], 0) + 1
    print("корпус: %d меток -> %s" % (len(corpus), OUT))
    print("распределение: %s" % ", ".join("%s %d" % kv for kv in sorted(dist.items())))
    agree = sum(1 for c in corpus
                if next(e for e in entries if e["id"] == c["id"])["section"] == c["section"])
    print("совпадение с текущим классификатором: %d/%d = %.1f %%"
          % (agree, len(corpus), 100.0 * agree / len(corpus)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
