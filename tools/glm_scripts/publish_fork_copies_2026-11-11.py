#!/usr/bin/env python3
"""Разложить сводные отчёты 11.11 по обоим форкам и проставить в них ссылки.

Запуск:  python -X utf8 publish_fork_copies_2026-11-11.py --plan
         python -X utf8 publish_fork_copies_2026-11-11.py --write
         python -X utf8 publish_fork_copies_2026-11-11.py --check

Почему раскладкой скрипт, а не «скинуть файлы руками»: в форках другая конвенция имён и другой
уровень relative-ссылок. В `docs\\reports\\` файл носит дату в начале
(`2026-11-11-full-measurement-report.md`), в `engine\\docs\\research\\` конвенция — имя темы, а
дата, если она нужна, стоит в конце (`audit-fork-2026-11-04.md`). Картинка ведёт на
`docs\\assets\\`, а в `llama.cpp` отчёты живут в отдельном каталоге `bench-3060ti\\` со своим
`assets\\`, поэтому `../assets/…svg` обязан стать `assets/…svg`. Ручной перенос на два десятка
файлов неминуемо дал бы битые ссылки — их и меряет `--check`.

Что переносится (по плану §1.4) и чем обосновано отклонение:
  engine:    общий отчёт, отчёт по форку Strata, отчёт по форку llama.cpp, предшественник
             `stock-vs-fork` и 16 приложений по семействам свипов + 18 диаграмм;
  llama.cpp: тот же комплект в `bench-3060ti\\` + те же 18 диаграмм (12 новых и шесть прежних
             диаграмм витрины, на которые ссылается общий отчёт).

Буквальная редакция плана §1.4 отводила llama.cpp только общий и llama-отчёты. Копия обязана быть
самодостаточной: три отчёта ссылаются друг на друга по кругу, шапка общего называет приложения
именем `…sweeps-appendix-*.md`, а на пару «сток против форка» ссылаются и общий, и llama-отчёт.
Оставить в форке ссылку на файл, которого там нет, значит выдать читателю битый путь, поэтому в
оба форка едет всё транзитивное замыкание ссылок. Приложения весят 84 КБ на пару языков — ценой
разрастания каталога жертвую осознанно.

Чего перенос НЕ делает: не трогает якоря первичника. Строка вида
`docs\\measurements\\grid-2026-11-08.md:41` указывает на основное дерево замеров, где первичник и
лежит; переписать её под раскладку форка — значит убить якорь. Поэтому имена заменяются только на
границе слова и только когда перед ними нет разделителя пути.
"""
import pathlib
import re
import sys

REPO = pathlib.Path(r"C:\Projects\Strata-3060Ti")
SRC = REPO / "docs" / "reports"
ASSETS = REPO / "docs" / "assets"
ENGINE = REPO / "engine"
LLAMA = REPO / "llama.cpp"

# Все диаграммы, на которые ссылается переносимый комплект: 12 новых плюс шесть прежних диаграмм
# витрины (models-windows, quant-compare, evolution-pp, evolution-q3, progress-96k, windows-vram).
# Переносится именно замыкание ссылок, а не «новые»: иначе отчёт в форке ссылался бы на картинку,
# которой там нет.
CHART_SVGS = ["dep-tg-window.svg", "dep-ncmoe.svg", "dep-superchunk.svg", "dep-fa.svg",
              "dep-mtp.svg", "dep-answer-len.svg", "dep-needle.svg", "dep-ttft.svg",
              "dep-stock-fork.svg", "dep-profile-axis.svg", "waterfall-96k.svg", "dep-days.svg",
              "models-windows.svg", "quant-compare.svg", "evolution-pp.svg", "evolution-q3.svg",
              "progress-96k.svg", "windows-vram.svg"]

# имя исходника без .md -> имя в форке; суффикс языка (.ru) сохраняется как есть
RENAMES = {
    "2026-11-11-full-measurement-report": "full-measurement-report",
    "2026-11-11-strata-fork-report": "strata-fork-report",
    "2026-11-11-llama-fork-report": "llama-fork-report",
    "2026-11-11-sweeps-appendix-": "sweeps-appendix-",
    "2026-11-08-stock-vs-fork": "stock-vs-fork-2026-11-08",
}
BASE_DOCS = ["2026-11-11-full-measurement-report", "2026-11-11-strata-fork-report",
             "2026-11-11-llama-fork-report", "2026-11-08-stock-vs-fork"]
APP_GLOB = "2026-11-11-sweeps-appendix-*.md"
APP_COUNT = 16

FORK_SETS = {
    "engine": {"dest": ENGINE / "docs" / "research",
               "assets": ENGINE / "docs" / "assets",
               "svg_prefix": "../assets/"},
    "llama": {"dest": LLAMA / "bench-3060ti",
              "assets": LLAMA / "bench-3060ti" / "assets",
              "svg_prefix": "assets/"},
}

EDGE = r"(?<![\\/\w.-])"
# переписываются только имена переносимых документов: в тексте живут и dated-упоминания чужих
# файлов (например `2026-11-07-strata-q36-full-report.md` в заметке о конвенции имён), и трогать
# их нельзя. Ключи сортируются по длине, чтобы более длинное имя не резалось более коротким.
KEYS = sorted(RENAMES, key=len, reverse=True)
MD_NAME = re.compile(EDGE + "(" + "|".join(re.escape(k) for k in KEYS) + ")")
LEFTOVER = MD_NAME
SVG_LINK = re.compile(r"\]\(\.\./assets/([a-z0-9-]+\.svg)\)")


def target_name(src_name: str) -> str:
    """Имя файла в форке по имени исходника (`…md` включительно)."""
    stem = src_name[:-3] if src_name.endswith(".md") else src_name
    for old in KEYS:
        if stem.startswith(old):
            return RENAMES[old] + stem[len(old):] + ".md"
    raise SystemExit(f"[FAIL] имя {src_name} не описано в RENAMES — перенос его не переименует")


def rewrite(text: str, svg_prefix: str) -> str:
    """Только имена переносимых документов и префикс картинок; всё остальное байт в байт."""
    text = MD_NAME.sub(lambda m: RENAMES[m.group(1)], text)
    if svg_prefix != "../assets/":
        text = SVG_LINK.sub(lambda m: "](" + svg_prefix + m.group(1) + ")", text)
    return text


def source_files() -> list[pathlib.Path]:
    out: list[pathlib.Path] = []
    for stem in BASE_DOCS:
        for suffix in ("", ".ru"):
            f = SRC / f"{stem}{suffix}.md"
            if not f.is_file():
                raise SystemExit(f"[FAIL] нет исходника {f}")
            out.append(f)
    apps = sorted(SRC.glob(APP_GLOB))
    if len(apps) != APP_COUNT:
        raise SystemExit(f"[FAIL] приложений найдено {len(apps)}, ждалось {APP_COUNT} — "
                         "проверь, что издатель отчётов отработал")
    return out + apps


def plan_rows(fork: str) -> list[tuple[pathlib.Path, pathlib.Path, bool]]:
    """(источник, назначение, текстовая правка) — ровно то, что напишет --write."""
    spec = FORK_SETS[fork]
    rows = [(f, spec["dest"] / target_name(f.name), True) for f in source_files()]
    for svg in CHART_SVGS:
        src = ASSETS / svg
        if not src.is_file():
            raise SystemExit(f"[FAIL] нет картинки {src}")
        rows.append((src, spec["assets"] / svg, False))
    return rows


def do_plan() -> int:
    for fork in ("engine", "llama"):
        rows = plan_rows(fork)
        md = sum(1 for _s, _d, c in rows if c)
        print(f"{fork}: {len(rows)} файлов, из них {md} текстовых (с переписанными ссылками), "
              f"{len(rows) - md} SVG без правок")
        for s, d, _c in rows:
            rel = d.relative_to(REPO).as_posix()
            mark = "обновить" if d.is_file() else "создать"
            print(f"  {mark:<8} {s.name:<52} -> {rel}")
    return 0


def do_write() -> int:
    for fork in ("engine", "llama"):
        spec = FORK_SETS[fork]
        spec["dest"].mkdir(parents=True, exist_ok=True)
        spec["assets"].mkdir(parents=True, exist_ok=True)
        wrote = same = 0
        for s, d, textual in plan_rows(fork):
            if textual:
                new = rewrite(s.read_text(encoding="utf-8"), spec["svg_prefix"])
                old = d.read_text(encoding="utf-8") if d.is_file() else None
                if old == new:
                    same += 1
                    continue
                d.write_text(new, encoding="utf-8")
            else:
                data = s.read_bytes()
                if d.is_file() and d.read_bytes() == data:
                    same += 1
                    continue
                d.write_bytes(data)
            wrote += 1
        print(f"{fork}: записано {wrote}, без изменений {same}")
    return 0


def do_check() -> int:
    """Три мерки на каждую копию: (1) файл на диске побайтово равен rewrite(исходника) — значит
    правка ссылок не съела лишнего и не оставила старого; (2) каждая внутренняя .md- и .svg-ссылка
    ведёт на файл внутри этого форка; (3) все 18 картинок на месте."""
    rc = 0
    for fork in ("engine", "llama"):
        spec = FORK_SETS[fork]
        root = (ENGINE if fork == "engine" else LLAMA).resolve()
        docs = links = 0
        for s, d, textual in plan_rows(fork):
            rel = d.relative_to(REPO).as_posix()
            if not d.is_file():
                print(f"[ПЛОХО] {fork}: нет перенесённого файла {rel}")
                rc = 1
                continue
            if not textual:
                if d.read_bytes() != s.read_bytes():
                    print(f"[ПЛОХО] {fork}: {d.name} отличается от исходника (SVG править нельзя)")
                    rc = 1
                continue
            docs += 1
            got = d.read_text(encoding="utf-8")
            if got != rewrite(s.read_text(encoding="utf-8"), spec["svg_prefix"]):
                print(f"[ПЛОХО] {fork}: {rel} не совпадает с rewrite(исходника) — "
                      "перенесено руками или устарело")
                rc = 1
            for href in re.findall(r"\]\(([^)\s]+)\)", got):
                if href.startswith(("http", "mailto:", "#")):
                    continue
                links += 1
                t = pathlib.Path((d.parent / href).resolve())
                try:
                    t.relative_to(root)
                except ValueError:
                    print(f"[ПЛОХО] {fork}/{d.name}: `{href}` уходит из форка ({t})")
                    rc = 1
                    continue
                if not t.exists():
                    print(f"[ПЛОХО] {fork}/{d.name}: нет цели `{href}`")
                    rc = 1
            if LEFTOVER.findall(got):
                print(f"[ПЛОХО] {fork}/{d.name}: осталось dated-имя вне пути — "
                      f"{sorted(set(LEFTOVER.findall(got)))[:3]}")
                rc = 1
        svgs = [p for p in spec["assets"].glob("*.svg") if p.name in CHART_SVGS]
        if len(svgs) != len(CHART_SVGS):
            print(f"[ПЛОХО] {fork}: SVG перенесено {len(svgs)} из {len(CHART_SVGS)}")
            rc = 1
        print(f"  {fork}: документов {docs}, внутренних ссылок {links}, "
              f"SVG {len(svgs)} из {len(CHART_SVGS)}")
    print("перенос сверен" if rc == 0 else "ЕСТЬ РАСХОЖДЕНИЯ")
    return rc


def main() -> int:
    if "--plan" in sys.argv[1:]:
        return do_plan()
    if "--write" in sys.argv[1:]:
        return do_write()
    if "--check" in sys.argv[1:]:
        return do_check()
    print("выберите режим: --plan | --write | --check")
    return 2


if __name__ == "__main__":
    sys.exit(main())
