#!/usr/bin/env python3
"""Различающие термины по вручную размеченному корпусу: чем один раздел отличается от остальных.

Нужно, чтобы правка FEATURES опиралась на фактическое содержание сегментов. Без этой меры
словарь признаков превращается в мою догадку, а `--labelcheck` начинает мерить её вместо
качества раскладки.

Тело сегмента читается целиком (thinking остаётся, вывод инструментов вырезается): классификатор
по первыми 2400 символам слеп на сегментах в сотни килобайт, а доменные якоря живут в середине.

    python label_corpus_terms_2026-11-11.py > ..\\2026-11-11_session\\label-corpus-terms.txt
"""
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, r"C:\Projects\Strata-3060Ti\docs")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import inbox_autopilot as ap        # noqa: E402
import parse_inbox as pi            # noqa: E402

CORPUS = Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-11_session"
              r"\label-corpus.json")
# Токены-кандидаты: латинические идентификаторы кода/флагов/путей и кириллические слова от 5 букв.
RE_TOKEN = re.compile(r"[a-z][a-z0-9_.\-/]{3,}|[а-яё]{5,}")
STOP = set("""the and for with this that from have been will you your are not but all they
their them than then when what which who how there here about after before into over under
plus minus per via nos one two three first second next last just like made make makes
сегмент сегмента документ документы дата источник раздел тема вопрос ответ задача задачи
работу работе работа строка строки файл файлы файла пути путь каталог папка папки
команда команд внутри можно нужно надо сейчас потом потом потому чтобы если если""".split())
CAP_CHARS = 400_000


def terms(text):
    return {t for t in RE_TOKEN.findall(text.lower()) if t not in STOP and len(t) > 3}


def main(argv):
    if len(argv) > 1 and argv[1] in ("--help", "-h"):
        print(__doc__)
        return 0
    root = ap.Root()
    corpus = ap.load_json(CORPUS, None)
    if not isinstance(corpus, list) or not corpus:
        print("корпус пуст: %s — проверка не состоялась" % CORPUS)
        return 2
    by_id = {e["id"]: e for e in ap.iter_inbox(root)}
    group_terms = defaultdict(list)
    group_n = Counter()
    missing = 0
    for c in corpus:
        e = by_id.get(c["id"])
        if e is None:
            missing += 1
            continue
        try:
            body = pi.segment_body(e["_file"], e["_seg"], keep_thinking=True, keep_tools=False)
        except Exception as ex:                      # noqa: BLE001
            print("id %s: тело не читается: %s" % (e["id"][:6], ex))
            missing += 1
            continue
        ts = terms(body[:CAP_CHARS])
        group_terms[c["section"]].append(ts)
        group_n[c["section"]] += 1
    if missing:
        print("не прочитано сегментов: %d — мера неполная" % missing)

    # Частота токена в группе против частоты во всех остальных: различающий токен живёт только здесь.
    other = defaultdict(int)
    for g, docs in group_terms.items():
        for d in docs:
            for t in d:
                other[t] += 1
    print("корпус: %d сегментов прочитано, групп: %s"
          % (sum(group_n.values()), ", ".join("%s %d" % (g, n) for g, n in sorted(group_n.items()))))
    for g in sorted(group_terms):
        if g == ap.IMPORTED_NAME:
            continue
        ins = Counter()
        for d in group_terms[g]:
            for t in d:
                ins[t] += 1
        disc = [(n, t) for t, n in ins.items() if other[t] == n and n >= 1]
        # Сортировка: сначала токены, встреченные в нескольких сегментах группы, потом редкие по корпусу.
        disc.sort(key=lambda x: (-x[0], x[1]))
        print("\n=== %s (%d сегм.) — токены, которых нет больше нигде в корпусе" % (g, group_n[g]))
        for n, t in disc[:24]:
            print("    %-40s в %d сегм." % (t[:40], n))
        shared = [(n, t) for t, n in ins.items() if other[t] > 0 and n >= 2]
        shared.sort(key=lambda x: (-x[0], x[1]))
        print("    --- общие с другими группами (в >=2 сегм. группы): %s"
              % ", ".join("%s/%d" % (t, n) for n, t in shared[:16]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
