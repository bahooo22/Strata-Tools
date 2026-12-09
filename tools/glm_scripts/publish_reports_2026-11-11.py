r"""Сборка и публикация сводных отчётов 11.11: проза черновика + блоки цифр из меры.

    python -X utf8 publish_reports_2026-11-11.py             # собрать в каталог сеанса (проверка)
    python -X utf8 publish_reports_2026-11-11.py --verify     # плюс гейт меры на СОБРАННОМ документе
    python -X utf8 publish_reports_2026-11-11.py --write      # плюс записать в docs/reports и править индексы

Почему скрипт, а не ручная вставка: блоки MASTER_*/DELTA_*/NEEDLES/REJECTS/SOURCEMAP печатает
мера `report_tables_2026-11-11.py`, и её же `--verify` обязана найти в документе ровно эти строки.
Любая ручная правка числа в таблице рассинхронизирует документ с первичником, и расхождение
всплывёт, только когда сводку пересоберут из новых jsonl.

Черновики прозы лежат в каталоге сеанса; метка блока (`<!-- MASTER_PP -->`) заменяется на метку +
строки блока. Потерянная метка — падение скрипта, а не документ без цифр. Приложения по семействам
сводятся из первичника `artifacts\benchmarks\*.jsonl` той же меры: там, где чисел нет, familial
печатает пустую таблицу и `check_sweeps()` краснеет, поэтому молча пропустить семейство нельзя.

В docs/ пишется только после --write: перенос вне рабочего дерева требует подтверждения, и
собранные файлы до этого момента живут в сеансе.
"""
from __future__ import annotations

import argparse
import importlib.util
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
SESSION = GLM / "2026-11-11_session"
REPO = pathlib.Path(r"C:\Projects\Strata-3060Ti")
DOCS = REPO / "docs"
REPORTS = DOCS / "reports"
DATE = "2026-11-11"

# Конвенция docs/reports: базовый .md — английский, .ru.md — русский (прецеденты 08.11 и 07.11).
SERIES = {
    "full": {"slug": "full-measurement-report",
             "ru": SESSION / f"report-full-draft-ru.md",
             "en": SESSION / f"report-full-draft-en.md"},
    "strata": {"slug": "strata-fork-report",
               "ru": SESSION / f"report-strata-draft-ru.md",
               "en": SESSION / f"report-strata-draft-en.md"},
    "llama": {"slug": "llama-fork-report",
              "ru": SESSION / f"report-llama-draft-ru.md",
              "en": SESSION / f"report-llama-draft-en.md"},
}
# Глоссарий пишется один раз и вставляется в каждый документ, где он нужен: вторая копия текста
# разошлась бы с первой при первой же правке термина.
GLOSSARY = {"ru": SESSION / "draft-glossary-ru.md", "en": SESSION / "draft-glossary-en.md"}

# Какие блоки цифр печатает каждый документ. Три отчёта самодостаточны, но не перепечатывают всю
# сводку: отчёт по форку не обязан знать про оси другого форка. Поэтому и `assemble`, и `verify`
# работают поднабором — иначе гейт меры краснел бы на строках, которых в этом документе нет по
# замыслу. Гейт покрытия ниже не даёт поднаборам вместе что-либо потерять.
DOC_BLOCKS = {
    "full": ["MASTER_PP", "MASTER_TG", "MASTER_TTFT", "DELTA_CODE", "DELTA_PROFILE",
             "DELTA_STOCK", "NEEDLES", "NEEDLE_POS", "OFFPROMPT", "HOLES", "REJECTS",
             "SOURCEMAP"],
    "strata": ["MASTER_PP", "MASTER_TG", "MASTER_TTFT", "DELTA_CODE", "DELTA_PROFILE",
               "NEEDLES", "NEEDLE_POS", "HOLES", "REJECTS", "SOURCEMAP"],
    "llama": ["MASTER_PP", "MASTER_TG", "MASTER_TTFT", "DELTA_STOCK", "NEEDLES", "NEEDLE_POS",
              "HOLES", "REJECTS", "SOURCEMAP"],
}
# Блоки, которые verify сознательно не проверяет: HOLES — список дыр, а не чисел.
VERIFY_SKIP = {"HOLES"}

# Строки карты документов: добавляем ссылки на новые отчёты, идемпотентно по подстроке-якорю.
INDEX_MAP = {
    "ru": DOCS / "README.md",
    "en": DOCS / "README.en.md",
}
INDEX_ANCHOR = "итог 07.11 по оптимизации и окнам"
INDEX_ANCHOR_EN = "2026-11-07 optimisation and window summary"
ROOT_README = REPO / "README.md"
ROOT_ANCHOR = "## Git и бэкапы"
ROOT_BLOCK_HEAD = "## Сводные отчёты 11.11 по всем замерам"

APPENDIX_TITLE = {
    "ru": "# Приложение к сводному отчёту: семейство `{fam}`\n\n"
          "Единая таблица по всем записям этого семейства: медиана и разброс pp, медиана tg, "
          "число повторов, длина промпта и путь первичника. Строки, где промпт короче "
          "1024 токенов, помечены «pp неканон»: такой pp не сравнивается со значениями сетки.\n",
    "en": "# Appendix to the full measurement report: `{fam}` family\n\n"
          "One table over every record in the family: median and spread of pp, median tg, repeat "
          "count, prompt length and the primary-source path. Rows whose prompt is shorter than "
          "1024 tokens are marked \"non-canonical pp\": such pp is not comparable with the grid.\n",
}


def load_reporter():
    spec = importlib.util.spec_from_file_location(
        "rep11", HERE / "report_tables_2026-11-11.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["rep11"] = mod
    spec.loader.exec_module(mod)
    return mod


MARKER_RE = re.compile(r"<!--\s*([A-Z][A-Z0-9_]*)\s*-->")


def assemble(text: str, pieces: dict[str, list[str]]) -> str:
    for name, rows in pieces.items():
        marker = f"<!-- {name} -->"
        if marker not in text:
            raise SystemExit(f"[FAIL] в черновике нет метки {marker} — блоку цифр некуда вставиться")
        if text.count(marker) != 1:
            raise SystemExit(f"[FAIL] метка {marker} встречается {text.count(marker)} раза")
        text = text.replace(marker, marker + "\n" + "\n".join(rows))
    stray = sorted({m.group(1) for m in MARKER_RE.finditer(text)} - set(pieces))
    if stray:
        raise SystemExit(f"[FAIL] в черновике метки {', '.join(stray)} — таких блоков в наборе "
                         "этого документа нет; либо добавь блок в DOC_BLOCKS, либо убери метку")
    return text


def coverage_gate(rep, data: dict, rejects: list[dict]) -> None:
    """Ни один блок меры не должен потеряться между тремя документами: объединение DOC_BLOCKS
    обязано покрыть все ключи blocks(). Падает и на забытый блок, и на опечатку в имени."""
    have = set().union(*(set(v) for v in DOC_BLOCKS.values()))
    want = set(rep.blocks(data, rejects, "ru"))
    if have != want:
        raise SystemExit(
            "[FAIL] DOC_BLOCKS не совпадает с набором меры: "
            f"нет в документах {sorted(want - have) or '-'}, "
            f"нет в мере {sorted(have - want) or '-'}")
    print(f"гейт покрытия: все {len(want)} блоков меры распределены по документам")


def glossary_lines(rep, lang: str) -> list[str]:
    """Глоссарий — готовая проза сеанса; блок отдаём списком строк, чтобы assemble был один путь."""
    path = GLOSSARY[lang]
    if not path.is_file():
        raise SystemExit(f"[FAIL] нет глоссария для языка {lang}: {path}")
    return path.read_text(encoding="utf-8").rstrip().splitlines()


def out_path(slug: str, lang: str) -> pathlib.Path:
    return REPORTS / (f"{DATE}-{slug}.ru.md" if lang == "ru" else f"{DATE}-{slug}.md")


def build(rep, data, rejects) -> dict[str, dict[str, str]]:
    """Сборка всех документов в памяти: {ключ: {язык: текст}}. Ничего не пишет."""
    pieces_cache: dict[str, dict[str, list[str]]] = {}
    for lang in ("ru", "en"):
        pb = dict(rep.blocks(data, rejects, lang))
        pb["GLOSSARY"] = glossary_lines(rep, lang)
        pieces_cache[lang] = pb
    built: dict[str, dict[str, str]] = {}
    for key, spec in SERIES.items():
        built[key] = {}
        for lang in ("ru", "en"):
            draft = spec[lang]
            if not draft.is_file():
                raise SystemExit(f"[FAIL] нет черновика {draft} — нечего собирать")
            names = DOC_BLOCKS[key] + ["GLOSSARY"]
            pieces = {n: pieces_cache[lang][n] for n in names}
            text = assemble(draft.read_text(encoding="utf-8").rstrip() + "\n", pieces)
            built[key][lang] = text
    built["appendix"] = {}
    for fam in rep.sweep_families():
        for lang in ("ru", "en"):
            # Строку первичника печатает сам `block_sweeps`; отдельная вставка head_sweeps давала
            # её дважды, а вместе с числом файлов — и расхождение двух копий на первой же правке.
            body = "\n".join(rep.block_sweeps(fam, lang))
            head = rep.head_sweeps(fam, lang).rstrip()
            if body.count(head) != 1:
                raise SystemExit(f"[FAIL] в приложении `{fam}` ({lang}) строка первичника "
                                 f"встречается {body.count(head)} раза, ожидался один")
            built["appendix"][f"{fam}:{lang}"] = (
                APPENDIX_TITLE[lang].format(fam=fam) + "\n" + body + "\n")
    return built


def verify_all(rep, data, rejects, docs: dict[str, str]) -> int:
    """Гейт меры на СОБРАННОМ документе. Язык берётся из составного ключа `отчёт:язык`, а не из
    имени файла: в сеансе собранные файлы зовутся `report-full-ru-<дата>.md`, и суффикс `.ru.md`
    тут не срабатывает ни у одного — весь прогон уходил в en и краснел на русских таблицах.
    Поднабор блоков — тот же, что и при сборке, иначе пропущенный блок краснеет как отсутствующий."""
    rc = 0
    for combo in sorted(docs):
        key, lang = combo.split(":")
        if key not in SERIES:
            raise SystemExit(f"[FAIL] в гейт попал документ не из серии отчётов: {combo}")
        rc |= rep.verify(pathlib.Path(docs[combo]), data, rejects, lang, only=DOC_BLOCKS[key])
    return rc


def patch_index(anchor: str, paths: list[tuple[str, str]],
                index: pathlib.Path, lang: str) -> None:
    """Строка карты документов: добавляем ссылки, если их ещё нет. Идемпотентно по подстроке."""
    text = index.read_text(encoding="utf-8")
    if all(p[0] in text for p in paths):
        print(f"индекс [{lang}]: ссылки 11.11 уже в {index.name}")
        return
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if anchor in line and line.startswith("|"):
            add = "".join(f", [{label}]({fn})" for fn, label in paths)
            lines[i] = line.replace(" | RU + EN |", f"{add} | RU + EN |")
            break
    else:
        raise SystemExit(f"[FAIL] в {index.name} нет строки карты с якорем «{anchor}» — "
                         "непонятно, куда вставлять ссылки")
    index.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"индекс [{lang}]: {index} — ссылки на отчёты 11.11 добавлены")


def patch_root_readme(paths: list[tuple[str, str]]) -> None:
    """Блок ссылок в корневом README. Он на уровень выше `docs/`, поэтому пути с префиксом `docs/`:
    без префикса ссылка ведёт в несуществующий `<корень>/reports/`.

    Идемпотентность держится по заголовку блока, а не по имени файла: прежний маркер проверял
    EN-имя `…-report.md`, а вставлялись RU-ссылки `…-report.ru.md`, маркер не совпадал никогда и
    второй прогон печатал блок дважды. Заодно каждая ссылка сверяется с диском — битый уровень
    паденияет здесь, а не остаётся битой ссылкой в README.
    """
    links = [(f"docs/{fn}", label) for fn, label in paths]
    for href, _ in links:
        if not (REPO / href).is_file():
            raise SystemExit(f"[FAIL] корневой README: ссылки «{href}» нет на диске — "
                             "путь собран не от того уровня")
    text = ROOT_README.read_text(encoding="utf-8")
    count = text.count(ROOT_BLOCK_HEAD)
    if count > 1:
        raise SystemExit(f"[FAIL] корневой README: заголовок блока стоит {count} раза — "
                         "сними дубль перед прогоном")
    if count == 1:
        print("корневой README: блок ссылок 11.11 уже есть")
        return
    if ROOT_ANCHOR not in text:
        raise SystemExit(f"[FAIL] в README.md нет якоря «{ROOT_ANCHOR}»")
    block = ["", ROOT_BLOCK_HEAD, "",
             "Один большой отчёт «до/после» плюс отдельный по каждому форку, на двух языках; "
             "цифры во всех — блоки меры `report_tables_2026-11-11.py`, проверенные её же "
             "`--verify`. Каждое число несёт якорь `файл:строка` на первичник.", ""]
    block += [f"- [{label}]({href})" for href, label in links]
    block.append("")
    text = text.replace(ROOT_ANCHOR, "\n".join(block) + "\n" + ROOT_ANCHOR, 1)
    ROOT_README.write_text(text, encoding="utf-8")
    print(f"корневой README: блок ссылок вставлен перед «{ROOT_ANCHOR}»")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="записать в docs/reports и править индексы")
    ap.add_argument("--verify", action="store_true",
                    help="прогнать меру --verify на собранных документах (не на черновиках)")
    ap.add_argument("--doc-blocks", metavar="КЛЮЧ",
                    help="напечатать через запятую проверяемые блоки этого документа: внешние "
                         "гейты (сводный аудит опубликованных копий) обязаны брать список отсюда, "
                         "иначе вторая копия таблицы разъедется с первой")
    a = ap.parse_args()
    if a.doc_blocks:
        if a.doc_blocks not in DOC_BLOCKS:
            print(f"[FAIL] ключа {a.doc_blocks} нет в DOC_BLOCKS "
                  f"({', '.join(sorted(DOC_BLOCKS))}) — проверка не состоялась")
            return 2
        print(",".join(sorted(set(DOC_BLOCKS[a.doc_blocks]) - VERIFY_SKIP)))
        return 0
    rep = load_reporter()
    data = rep.load(rep.DATA)
    rejects = rep.load(rep.REJECTS)["rows"] if rep.REJECTS.is_file() else []
    coverage_gate(rep, data, rejects)
    built = build(rep, data, rejects)

    written: dict[str, str] = {}
    for key, langs in built.items():
        if key == "appendix":
            for combo, text in langs.items():
                fam, lang = combo.split(":")
                out = SESSION / f"sweeps-appendix-{fam}-{lang}-{DATE}.md"
                out.write_text(text, encoding="utf-8")
                written[combo] = str(out)
                print(f"сухо[{lang}] {fam}: {len(text.splitlines())} строк, "
                      f"{len(text.encode('utf-8'))} байт")
            continue
        for lang, text in langs.items():
            out = SESSION / f"report-{key}-{lang}-{DATE}.md"
            out.write_text(text, encoding="utf-8")
            written[f"{key}:{lang}"] = str(out)
            print(f"сборка [{lang}] {key}: {out} ({len(text.splitlines())} строк, "
                  f"{len(text.encode('utf-8'))} байт)")

    rc = 0
    if a.verify:
        docs = {k: v for k, v in written.items() if k.split(":")[0] in SERIES}
        rc = verify_all(rep, data, rejects, docs)
        print(" гейт --verify на собранном: OK" if rc == 0 else " гейт --verify: РАСХОЖДЕНИЕ")
    if not a.write:
        print("\n[dry-run] в docs/ не записывал; документы лежат в каталоге сеанса")
        return rc

    targets: dict[str, list[str]] = {"ru": [], "en": []}
    for key, spec in SERIES.items():
        for lang in ("ru", "en"):
            dest = out_path(spec["slug"], lang)
            dest.write_text(pathlib.Path(written[f"{key}:{lang}"]).read_text(encoding="utf-8"),
                            encoding="utf-8")
            targets[lang].append(str(dest))
            print(f"записан {dest}")
    for combo, text in built["appendix"].items():
        fam, lang = combo.split(":")
        dest = out_path(f"sweeps-appendix-{fam}", lang)
        dest.write_text(text, encoding="utf-8")
        targets[lang].append(str(dest))
        print(f"записано приложение {dest}")

    if rc:
        print("[FAIL] запись сделана, но гейт меры краснел — правь черновик или блоки")
        return rc

    slug_paths = {
        "ru": [("reports/2026-11-11-full-measurement-report.ru.md", "сводный отчёт по всем замерам"),
               ("reports/2026-11-11-strata-fork-report.ru.md", "отчёт по форку Strata"),
               ("reports/2026-11-11-llama-fork-report.ru.md", "отчёт по форку llama.cpp")],
        "en": [("reports/2026-11-11-full-measurement-report.md", "full measurement report"),
               ("reports/2026-11-11-strata-fork-report.md", "Strata fork report"),
               ("reports/2026-11-11-llama-fork-report.md", "llama.cpp fork report")],
    }
    patch_index(INDEX_ANCHOR, slug_paths["ru"], INDEX_MAP["ru"], "ru")
    patch_index(INDEX_ANCHOR_EN, slug_paths["en"], INDEX_MAP["en"], "en")
    patch_root_readme(slug_paths["ru"][:3])
    return 0


if __name__ == "__main__":
    sys.exit(main())
