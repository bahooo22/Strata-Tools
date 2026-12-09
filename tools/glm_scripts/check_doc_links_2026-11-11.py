#!/usr/bin/env python3
"""Мерка живости markdown-ссылок внутри отчётов: каждый `](путь)` обязан вести на файл диска.

`check_anchors.py` сверяет только якоря `файл:строка` и не берёт `.svg`, поэтому ссылка вида
`../assets/dep-mtp.svg` или соседний отчёт `.md` остаются вне проверки. Между тем именно такие
ссылки дают две разные поверхности: GitHub рендерит их от папки самого файла, а витрина
(`docs/app.js`, `resolve()` от `dirOf(d.path)`) — от корня `docs/`. Ошибиться на уровень легко:
именно так корневой README получил `reports/…` вместо `docs/reports/…`.

Мерка разрешает каждый путь относительно папки документа и требует, чтобы файл существовал.
Отдельно проверяет, что после нормализации путь не уходит из проверяемого дерева: по умолчанию
это `docs/` (витрина), для копий в форках границу задают флагом `--root`, иначе каждый `../`
в `bench-3060ti/` краснел бы как уход наружу.

Запуск:  python -X utf8 check_doc_links_2026-11-11.py <файл отчёта> [...] [--root КАТАЛОГ] [--selftest]
rc=1 если есть битая ссылка или уход за пределы проверяемого дерева, rc=2 если вход пуст (проверка не была).
"""
import pathlib
import re
import sys
import urllib.parse

DOCS = pathlib.Path(r"C:\Projects\Strata-3060Ti\docs")
LINK = re.compile(r"\]\(([^)\s]+)\)")
EXTERNAL = ("http://", "https://", "mailto:", "#")
FENCED = re.compile(r"```.*?```", re.S)
INLINE_CODE = re.compile(r"`[^`\n]*`")


def prose(text: str) -> str:
    """Только проза: в коде и в inline-коде ссылки — иллюстрация синтаксиса, а не обещание
    файла. Без этого `README.md:203` с примером `[alt](url)` краснел как битая ссылка."""
    return INLINE_CODE.sub("", FENCED.sub("", text))


def slugify(heading: str) -> str:
    """Якорь по правилу GitHub: нижний регистр, пунктуация вычёркивается, пробелы становятся
    дефисами (`### Swift 1.5` -> `swift-15`). Нужен потому, что `docs/build.md#cuda` — это живая
    ссылка на файл `build.md`, а не файл с литеральным именем «build.md#cuda»: без отсечения
    фрагента мерка краснила 17 таких ссылок в README обоих форков."""
    s = re.sub(r"[^\w\- ]", "", heading.strip().lower(), flags=re.UNICODE)
    return re.sub(r" +", "-", s)


HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$", re.M)
EXPLICIT_ID = re.compile(r"<a\s+(?:id|name)\s*=\s*[\"']?([^\"'\s>]+)", re.I)


def anchors(md: pathlib.Path) -> set[str]:
    """Все якоря markdown-файла: сгенерированные из заголовков (с нумерацией коллизионных, как на
    GitHub) плюс явные `<a id=..>`. Из fenced-кода заголовки выбрасываются, а inline-код внутри
    заголовка — НЕТ: `## Connect your apps: `strata connect`` даёт якорь
    `connect-your-apps-strata-connect`, и prose() здесь обрезал бы его до `connect-your-apps`,
    что покраснило бы живую ссылку README форка."""
    text = FENCED.sub("", md.read_text(encoding="utf-8", errors="replace"))
    seen: dict[str, int] = {}
    out: set[str] = set()
    for _, title in HEADING.findall(text):
        base = slugify(title)
        if not base:
            continue
        n = seen.get(base, 0)
        seen[base] = n + 1
        out.add(base if n == 0 else f"{base}-{n}")
    out.update(slugify(a) for a in EXPLICIT_ID.findall(text))
    return out


def check(files: list[pathlib.Path], root: pathlib.Path = DOCS) -> int:
    rc = 0
    total = 0
    anchor_total = 0
    cache: dict[pathlib.Path, set[str]] = {}
    for f in files:
        base = f.parent
        broken = 0
        hrefs = [h for h in LINK.findall(prose(f.read_text(encoding="utf-8")))
                 if not h.startswith(EXTERNAL)]
        total += len(hrefs)
        for href in hrefs:
            path_part, _, frag = href.partition("#")
            frag = frag.split("?")[0] if "?" in frag else frag
            target = pathlib.Path(str(base / path_part).replace("\\", "/")).resolve()
            try:
                target.relative_to(root.resolve())
                inside = True
            except ValueError:
                inside = False
            if not inside:
                print(f"[ПЛОХО] {f.name}: `{href}` уходит за пределы {root} ({target})")
                rc = 1
                broken += 1
            elif not target.exists():
                print(f"[ПЛОХО] {f.name}: нет файла или каталога по ссылке `{href}` ({target})")
                rc = 1
                broken += 1
            elif frag and target.is_file() and target.suffix == ".md":
                if target not in cache:
                    cache[target] = anchors(target)
                anchor_total += 1
                if urllib.parse.unquote(frag) not in cache[target]:
                    print(f"[ПЛОХО] {f.name}: в {target.name} нет якоря `#{frag}` "
                          f"(заголовков, дающих такой slug, не найдено)")
                    rc = 1
                    broken += 1
        print(f"  {f.name}: ссылок {len(hrefs)}, битых {broken}")
    print(f"итого проверено ссылок: {total} по {len(files)} файлам, "
          f"из них с якорем: {anchor_total}")
    if not total:
        print("[ПЛОХО] ни одной внутренней ссылки — проверка не состоялась")
        return 1
    return rc


def selftest(tmp: pathlib.Path) -> int:
    """Саботаж: живая ссылка и каталог проходят, битая, уход за корень и текст в code — падают;
    та же ссылка зелёная при широком корне (доказательство, что `--root` двигает границу),
    пустой вход — провал меры, а не «находок нет»."""
    (tmp / "docs" / "assets").mkdir(parents=True)
    (tmp / "docs" / "reports").mkdir(parents=True)
    (tmp / "docs" / "assets" / "ok.svg").write_text("<svg/>", encoding="utf-8")
    good = tmp / "docs" / "reports" / "good.md"
    good.write_text("![картинка](../assets/ok.svg)\n\n[сосед](good.md)\n\n"
                    "каталог: [assets/](../assets/)\n\n"
                    "пример синтаксиса: `[alt](url)` и блок\n```\n](nope.md)\n```\n",
                    encoding="utf-8")
    bad = tmp / "docs" / "reports" / "bad.md"
    bad.write_text("[битая](../assets/nope.svg)\n", encoding="utf-8")
    out = tmp / "docs" / "reports" / "out.md"
    out.write_text("[наружу](../../outside.md)\n", encoding="utf-8")
    wide = tmp / "docs" / "reports" / "wide.md"
    wide.write_text("[шире корня](../../extra.svg)\n", encoding="utf-8")
    (tmp / "extra.svg").write_text("<svg/>", encoding="utf-8")
    root = tmp / "docs"
    if check([good], root) != 0:
        print("[ПЛОХО] самотест: живые ссылки (файл, сосед, каталог, код) красные")
        return 1
    if check([bad], root) == 0:
        print("[ПЛОХО] самотест: битая ссылка не поймана")
        return 1
    if check([out], root) == 0:
        print("[ПЛОХО] самотест: уход за docs/ не пойман")
        return 1
    if check([wide], root) == 0:
        print("[ПЛОХО] самотест: ссылка выше корня не поймана — флаг --root ни на что не влияет")
        return 1
    if check([wide], tmp) != 0:
        print("[ПЛОХО] самотест: та же ссылка красная при широком корне — граница не сдвинулась")
        return 1
    twin = tmp / "docs" / "reports" / "twin.md"
    twin.write_text("[битая1](../assets/nope.svg)\n\n[битая2](../assets/nope2.svg)\n",
                    encoding="utf-8")
    if (two := check([twin], root)) != 1:
        print(f"[ПЛОХО] самотест: две битые ссылки дали rc={two}; rc=2 зарезервирован под"
              f" «проверка не состоялась» — сводный аудит прочитал бы находки как пустой вход")
        return 1
    # Якоря: без отсечения фрагента `docs/build.md#cuda` краснело как «нет файла» — живые
    # ссылки обоих форков давали 17 ложных находок. Теперь фрагмент проверяется отдельно:
    # по slug заголовка (включая кириллицу и явный <a id>) и с требованием падения на выдумке.
    targ = tmp / "docs" / "reports" / "targ.md"
    targ.write_text("## CUDA\n\n### Swift 1.5\n\n## Подключить приложения\n\n"
                    "## Connect your apps: `strata connect`\n\n"
                    '<a id="custom"></a>\n\n```\n## не заголовок из кода\n```\n',
                    encoding="utf-8")
    anch_ok = tmp / "docs" / "reports" / "anch_ok.md"
    anch_ok.write_text("[c](targ.md#cuda)\n\n[s](targ.md#swift-15)\n\n"
                       "[п](targ.md#подключить-приложения)\n\n"
                       "[pct](targ.md#%D0%BF%D0%BE%D0%B4%D0%BA%D0%BB%D1%8E%D1%87%D0%B8%D1%82%D1%8C-"
                       "%D0%BF%D1%80%D0%B8%D0%BB%D0%BE%D0%B6%D0%B5%D0%BD%D0%B8%D1%8F)\n\n"
                       "[id](targ.md#custom)\n\n[без якоря](targ.md)\n\n"
                       "[код в заголовке](targ.md#connect-your-apps-strata-connect)\n",
                       encoding="utf-8")
    if (a := check([anch_ok], root)) != 0:
        print(f"[ПЛОХО] самотест: живые якоря (slug, кириллица, percent-encoding, <a id>, "
              f"inline-код в заголовке) красные rc={a} — мера отсекает фрагмент неверно")
        return 1
    anch_bad = tmp / "docs" / "reports" / "anch_bad.md"
    anch_bad.write_text("[выдумка](targ.md#нет-такого-заголовка)\n\n"
                        "[заголовок из кода](targ.md#не-заголовок-из-кода)\n", encoding="utf-8")
    if (b := check([anch_bad], root)) != 1:
        print(f"[ПЛОХО] самотест: несуществующий якорь или якорь из fenced-блока не пойман "
              f"(rc={b}) — мера молчит на мёртвых ссылках внутрь файла")
        return 1
    ghost = tmp / "docs" / "reports" / "ghost.md"
    ghost.write_text("[файла нет](../assets/nope.md#cuda)\n", encoding="utf-8")
    if (g := check([ghost], root)) != 1:
        print(f"[ПЛОХО] самотест: ссылка на отсутствующий файл с якорем дала rc={g} — "
              f"фрагмент скрыл отсутствие файла")
        return 1
    if check([], root) == 0:
        print("[ПЛОХО] самотест: пустой вход прошёл как успех")
        return 1
    print("самотест: 10 контролей пройдены (живые+каталог+код / битая / наружу / "
          "корень уже и шире / две находки = rc=1 / живые якоря / выдуманный якорь / "
          "файл с якорем отсутствует / пустой вход)")
    return 0


def main() -> int:
    args, root = [], DOCS
    argv = sys.argv[1:]
    i = 0
    while i < len(argv):
        if argv[i] == "--root":
            if i + 1 >= len(argv):
                print("[FAIL] --root без каталога: проверка не состоялась")
                return 2
            root = pathlib.Path(argv[i + 1])
            i += 2
            continue
        if argv[i] != "--selftest":
            args.append(argv[i])
        i += 1
    if "--selftest" in argv:
        import tempfile
        with tempfile.TemporaryDirectory() as box:
            return selftest(pathlib.Path(box))
    if not root.is_dir():
        print(f"[FAIL] корень не читается как каталог: {root} — проверка не состоялась")
        return 2
    files = [pathlib.Path(a) for a in args]
    if not files:
        print("[FAIL] не задано ни одного файла: мерка без входа не проводится")
        return 2
    missing = [str(f) for f in files if not f.is_file()]
    if missing:
        print("[FAIL] вход нечитаем: " + ", ".join(missing))
        return 2
    return check(files, root)


if __name__ == "__main__":
    sys.exit(main())
