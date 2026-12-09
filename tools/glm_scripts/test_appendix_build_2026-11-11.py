#!/usr/bin/env python3
"""Саботаж-контроль сборки приложений и правки корневого README.

    python -X utf8 test_appendix_build_2026-11-11.py

Мера нужна потому, что приложение к отчёту собирается не из черновика, а прямо из блоков меры, и
гейт `--verify` его не проверяет: он сверяет только три отчёта. Значит, дефект вида «строка
первичника напечатана дважды» (было в первой редакции сборщика) или «приложение пустое» прошёл бы
в `docs\\reports\\` молча. Проверяются три поверхности: единственность строки первичника в 16
приложениях плюс её саботажи (двойная строка, пустое тело), и правка корневого README —
идемпотентность повторного вызова, префикс `docs/` у ссылок и падение на ссылке без файла.
"""
import importlib.util
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
PUB = HERE / "publish_reports_2026-11-11.py"
REP = HERE / "report_tables_2026-11-11.py"


def load(path: pathlib.Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    rep = load(REP, "rep_tables")
    pub = load(PUB, "pub_reports")
    rc = 0

    # Контроль: в собранном виде строка первичника стоит в каждом приложении ровно один раз.
    built = pub.build(rep, rep.load(rep.DATA),
                      rep.load(rep.REJECTS)["rows"] if rep.REJECTS.is_file() else [])
    for combo, text in sorted(built["appendix"].items()):
        fam, lang = combo.split(":")
        head = rep.head_sweeps(fam, lang).rstrip()
        n = text.count(head)
        if n != 1:
            print(f"[ПЛОХО] {combo}: строка первичника встречается {n} раза")
            rc = 1
    if not rc:
        print(f"контроль: {len(built['appendix'])} приложений, строка первичника везде одна")

    # Саботаж 1: повторяем строку первичника внутри тела — ровно то, что делала прежняя
    # редакция сборщика (head_sweeps отдельно + head_sweeps внутри block_sweeps). Подменять
    # сам head_sweeps бессмысленно: тело строится из него же, и гейт бы не увидел разницы.
    saved = rep.block_sweeps
    rep.block_sweeps = lambda fam, lang="ru", _s=saved: [_s(fam, lang)[0], ""] + _s(fam, lang)
    try:
        pub.build(rep, rep.load(rep.DATA),
                  rep.load(rep.REJECTS)["rows"] if rep.REJECTS.is_file() else [])
        print("[ПЛОХО] саботаж1 не пойман: сборщик не заметил двойную строку первичника")
        rc = 1
    except SystemExit as exc:
        print(f"саботаж1 пойман: {exc}")
    finally:
        rep.block_sweeps = saved

    # Саботаж 2: пустое тело приложения (семейство не дал ни одной строки) — тоже провал.
    saved_blocks = rep.block_sweeps
    rep.block_sweeps = lambda fam, lang="ru": []
    try:
        built2 = pub.build(rep, rep.load(rep.DATA), [])
        empty = [c for c, t in built2["appendix"].items() if not t.strip()]
        if not empty:
            print("[ПЛОХО] саботаж2 не пойман: пустое приложение прошло сборку")
            rc = 1
        else:
            print(f"саботаж2 пойман: пустых приложений {len(empty)}")
    except SystemExit as exc:
        print(f"саботаж2 пойман: {exc}")
    finally:
        rep.block_sweeps = saved_blocks

    # Идемпотентность и уровень ссылок корневого README. Прежняя редакция `patch_root_readme`
    # проверяла наличие EN-имени, а вставляла RU-ссылки без префикса `docs/`: маркер не срабатывал
    # никогда, второй прогон печатал блок повторно, а ссылка вела в несуществующий каталог.
    # Здесь и то, и другое ловится на песочнице, живой README не трогается.
    paths3 = [("reports/2026-11-11-full-measurement-report.ru.md", "сводный отчёт по всем замерам"),
              ("reports/2026-11-11-strata-fork-report.ru.md", "отчёт по форку Strata"),
              ("reports/2026-11-11-llama-fork-report.ru.md", "отчёт по форку llama.cpp")]
    with tempfile.TemporaryDirectory() as box:
        tmp = pathlib.Path(box)
        (tmp / "docs" / "reports").mkdir(parents=True)
        for fn, _ in paths3:
            (tmp / "docs" / fn).write_text("первичник\n", encoding="utf-8")
        readme = tmp / "README.md"
        readme.write_text("тело\n\n" + pub.ROOT_ANCHOR + "\n", encoding="utf-8")
        saved_repo, saved_readme = pub.REPO, pub.ROOT_README
        pub.REPO, pub.ROOT_README = tmp, readme
        try:
            pub.patch_root_readme(paths3)
            pub.patch_root_readme(paths3)
            text = readme.read_text(encoding="utf-8")
            heads = text.count(pub.ROOT_BLOCK_HEAD)
            links = text.count("](docs/reports/2026-11-11-")
            if heads != 1 or links != 3:
                print(f"[ПЛОХО] корневой README: блоков {heads} (ждём 1), "
                      f"ссылок `docs/reports/` {links} (ждём 3)")
                rc = 1
            else:
                print("контроль README: повторный вызов ничего не добавил, "
                      "ссылки с префиксом `docs/`")
            # Саботаж 3: ссылка без файла на диске обязана падать, а не уходить в README.
            (tmp / "docs" / "reports" / "2026-11-11-strata-fork-report.ru.md").unlink()
            readme.write_text("тело\n\n" + pub.ROOT_ANCHOR + "\n", encoding="utf-8")
            try:
                pub.patch_root_readme(paths3)
                print("[ПЛОХО] саботаж3 не пойман: битая ссылка прошла в README")
                rc = 1
            except SystemExit as exc:
                print(f"саботаж3 пойман: {exc}")
        finally:
            pub.REPO, pub.ROOT_README = saved_repo, saved_readme

    print("ВСЁ" if rc == 0 else "ЕСТЬ РАСХОЖДЕНИЯ")
    return rc


if __name__ == "__main__":
    sys.exit(main())
