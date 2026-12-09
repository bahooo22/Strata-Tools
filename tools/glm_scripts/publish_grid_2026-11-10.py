r"""Публикация сетки 10.11: черновик прозы + блоки цифр из меры -> документы в docs/.

    python -X utf8 publish_grid_2026-11-10.py            # собрать документы в glm (проверка)
    python -X utf8 publish_grid_2026-11-10.py --write     # плюс записать в docs/ и docs/assets

Почему скрипт, а не ручная вставка: блоки GRID/Q3/Q3P/NEEDLES/HOLES печатает мера
`evolution_report_2026-11-10.py`, и её же гейт `--verify` обязана найти в документе ровно эти
строки. Любая ручная правка числа в таблице рассинхронизирует документ с первичником, и
расхождение всплывёт только через неделю, когда сводку пересоберут из новых jsonl.

Документы собираются из черновиков прозы (они пишутся в каталоге сеанса) так: метка блока
заменяется на метку + строки блока. Если метка в черновике потеряна — скрипт падает, а не
публикует документ без цифр.

В docs/ пишется только после --write: перенос вне рабочего дерева требует подтверждения
пользователя, и собранные файлы до этого момента живут в сеансе.
"""
from __future__ import annotations

import argparse
import importlib.util
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
SESSION = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-10_session")
DOCS = pathlib.Path(r"C:\Projects\Strata-3060Ti\docs")
DATA = SESSION / "evolution-data.json"
DRAFTS = {"ru": SESSION / "grid-2026-11-10-draft-ru.md", "en": SESSION / "grid-2026-11-10-draft-en.md"}
OUT = {"ru": DOCS / "measurements" / "grid-2026-11-10.md", "en": DOCS / "measurements" / "grid-2026-11-10.en.md"}
INDEX = {"ru": DOCS / "measurements" / "README.md", "en": DOCS / "measurements" / "README.en.md"}
ROW = {"ru": "| [grid-2026-11-10.md](grid-2026-11-10.md) | полная сетка эволюции форков: "
              "восемь линий x пять окон, две оси q3 (код и профиль), иглы и потолок стока | 10.11 |",
       "en": "| [grid-2026-11-10.md](grid-2026-11-10.en.md) | full fork-evolution grid: "
             "eight lines x five windows, two q3 axes (code and profile), needles and the stock ceiling | 10.11 |"}


def load_reporter():
    spec = importlib.util.spec_from_file_location("evrep", HERE / "evolution_report_2026-11-10.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["evrep"] = mod
    spec.loader.exec_module(mod)
    return mod


def assemble(text: str, blocks: dict[str, list[str]]) -> str:
    for name, rows in blocks.items():
        marker = f"<!-- {name} -->"
        if marker not in text:
            raise SystemExit(f"[FAIL] в черновике нет метки {marker} — блоку цифр некуда вставиться")
        if text.count(marker) != 1:
            raise SystemExit(f"[FAIL] метка {marker} встречается {text.count(marker)} раза")
        text = text.replace(marker, marker + "\n" + "\n".join(rows))
    return text


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="записать в docs/ и docs/assets")
    a = ap.parse_args()
    rep = load_reporter()
    data = rep.load(DATA)
    built: dict[str, str] = {}
    for lang, draft in DRAFTS.items():
        text = assemble(draft.read_text(encoding="utf-8").rstrip() + "\n", rep.blocks(data, lang))
        out = SESSION / f"grid-2026-11-10-{lang}.md"
        out.write_text(text, encoding="utf-8")
        built[lang] = str(out)
        print(f"сборка [{lang}]: {out} ({len(text.splitlines())} строк, {len(text.encode('utf-8'))} байт)")
    svgs = {name: (rep.svg_pp(data) if name == "evolution-pp.svg" else rep.svg_q3(data))
            for name in ("evolution-pp.svg", "evolution-q3.svg")}
    for name, svg in svgs.items():
        (SESSION / name).write_text(svg, encoding="utf-8")
        print(f"график: {SESSION / name} ({len(svg.encode('utf-8'))} байт)")
    if not a.write:
        print("\n[dry-run] в docs/ не записывал; документы и SVG лежат в каталоге сеанса")
        return 0
    for lang, path in OUT.items():
        path.write_text(pathlib.Path(built[lang]).read_text(encoding="utf-8"), encoding="utf-8")
        print(f"записан {path}")
        idx = INDEX[lang]
        lines = idx.read_text(encoding="utf-8").splitlines()
        if not any("grid-2026-11-10" in l for l in lines):
            # Якорь — самая свежая строка индекса (сетка 09.11), а не 08.11: ряды ниже 09.11
            # исторические (31.10, 01.11, 02.11), и вставка после 08.11 поставила бы 10.11
            # раньше более нового документа.
            for i, l in enumerate(lines):
                if "kernel-progress-2026-11-09" in l:
                    lines.insert(i + 1, ROW[lang])
                    break
            else:
                raise SystemExit(f"[FAIL] в {idx.name} нет строки kernel-progress-2026-11-09 — "
                                 "непонятно, куда вставлять")
            idx.write_text("\n".join(lines) + "\n", encoding="utf-8")
            print(f"индекс: {idx} — строка 10.11 добавлена")
        else:
            print(f"индекс: {idx} — строка 10.11 уже есть")
    for name, svg in svgs.items():
        (DOCS / "assets" / name).write_text(svg, encoding="utf-8")
        print(f"ассет: {DOCS / 'assets' / name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
