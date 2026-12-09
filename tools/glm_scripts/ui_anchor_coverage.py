#!/usr/bin/env python3
"""Полное покрытие якорей ui-compare.md: вердикт по КАЖДОЙ ссылке «файл:строка».

Проблема, которую мерка закрывает: прежняя сверка резолвила только голое имя и разворачивал
его в каталог документации, поэтому `app.js:190` из gateway-абзаца давало ложное «ок»
(строка непустая, но из другого файла), а `gw/…` вообще не проверялось. Теперь разрешение
одно для трёх видов ссылок: сокращение из легенды (`web/`, `ui/`, `gw/`), явный путь с
каталогом и голое имя (приоритет - gateway, потом каталог документации).

Печатает: разбивку по видам ссылок и список всех ненайденных и пустых координат с номером
строки документа.

Режим `--pin` читает строки не с диска, а из ревизий, которые названы в задании (engine
72fd5013, harness 9917395) - через `git show`, деревья не трогая. Это мерка «якорь жив на пине»,
отдельная от «якорь жив на диске»: у диска HEAD уже 6401c40, и расхождение двух вердиктов
значит, что координата поехала относительно названного ревизора.

Запуск: python ui_anchor_coverage.py [--selftest] [--full] [--pin]
"""
import pathlib
import re
import subprocess
import sys

DOC = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm"
                   r"\2026-11-08_session\ui-compare.md")
TREE = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti")
ANCHOR = re.compile(r"`([^`\s]+?):(\d+)(?:-\d+)?`")
TRIVIAL = re.compile(r"^[\s)\]}]*(?:[()\{\}\];,.]*[\s]*)$")
PRE = {"web/": "engine/serve/web/", "ui/": "llama-pr/tools/ui/", "gw/": "harness/gateway/"}
# приоритет для голых имён: сначала gateway (там живёт сравнение), потом каталог документации
BARE_ORDER = ["harness/gateway/web", "harness/gateway", "harness", "engine/serve/web", "docs"]
# ревизии из задания; файла в них нет - вердикт «нет в пине», а не «ок с диска»
PIN = {"harness": "9917395", "engine": "72fd5013"}
_cache = {}


def resolve(rel):
    """(путь, как развёрнуто) либо (None, причина). Только проверка существованием."""
    for short, full in PRE.items():
        if rel.startswith(short):
            rest = rel[len(short):]
            hit = TREE / full / rest
            return (hit, f"сокращение {short}") if hit.is_file() else (None, f"нет {full}{rest}")
    if "/" in rel:
        hit = TREE / rel
        return (hit, "явный путь") if hit.is_file() else (None, f"нет {rel}")
    for pre in BARE_ORDER:
        hit = TREE / pre / rel
        if hit.is_file():
            return hit, f"голое -> {pre}"
    return None, f"нет {rel} ни в одном из {len(BARE_ORDER)} корней"


def repo_of(hit):
    """(имя репозитория, путь внутри него) либо (None, None) для каталогов вне репозиториев."""
    try:
        rel = hit.relative_to(TREE)
    except ValueError:
        return None, None
    parts = rel.parts
    if not parts or parts[0] not in PIN:
        return None, None
    return parts[0], pathlib.Path(*parts[1:]).as_posix()


def lines_at_pin(repo, rel):
    """Строки файла на пинной ревизии; None, если файла там нет. Деревья не читаются и не пишутся."""
    key = (repo, rel)
    if key in _cache:
        return _cache[key]
    rev = PIN[repo]
    r = subprocess.run(["git", "-C", str(TREE / repo), "show", f"{rev}:{rel}"],
                       capture_output=True)
    out = None if r.returncode else r.stdout.decode("utf-8", "replace").splitlines()
    _cache[key] = out
    return out


def lines_of(hit, pin):
    """(строки, как читали): на пине берут git show, для файлов вне пинных репозиториев - диск."""
    repo, inner = repo_of(hit)
    if pin and repo:
        return lines_at_pin(repo, inner), f"{PIN[repo]}:{inner}"
    if pin:
        return hit.read_text(encoding="utf-8", errors="replace").splitlines(), "вне пина, диск"
    return hit.read_text(encoding="utf-8", errors="replace").splitlines(), "диск"


def verdict(rel, num, pin=False):
    """(статус, пояснение): ok / trivial (пустая или техсимволы) / missing."""
    hit, how = resolve(rel)
    if hit is None:
        return "missing", how
    lines, whence = lines_of(hit, pin)
    if lines is None:
        return "missing", f"{how}: {hit.relative_to(TREE).as_posix()} нет в репозитории на {whence}"
    if num > len(lines):
        return "missing", f"{how}: в {hit.name} ({whence}) только {len(lines)} строк"
    row = lines[num - 1].strip()
    if TRIVIAL.match(row):
        return "trivial", f"{how}: {hit.name}:{num} пуста/техсимволы [{row}] ({whence})"
    return "ok", f"{how}: {hit.relative_to(TREE).as_posix()}:{num} -> {row[:56]} [{whence}]"


def selftest():
    """Саботаж-контроль: сокращения разворачиваются в легенду, а не в docs, голое имя не
    уезжает в docs, выдуманного файла и номера за концом файла «ок» не дают.
    Плюс проверка, что режим --pin действительно читает ревизию, а не диск."""
    bad = 0
    for rel, num, want in [("app.js", 190, "ok"), ("app.js", 218, "ok"),
                           ("net-takogo.js", 5, "missing"), ("app.js", 999999, "missing"),
                           ("gw/server.py", 203, "ok"), ("web/index.html", 1, "ok"),
                           ("ui/net-takogo.html", 1, "missing")]:
        got, why = verdict(rel, num)
        if got != want:
            print(f"selftest: {rel}:{num} ждали {want}, получили {got} ({why})")
            bad += 1
    for rel, want in [("gw/server.py", TREE / "harness/gateway/server.py"),
                      ("web/app.js", TREE / "engine/serve/web/app.js"),
                      ("ui/src/app.html", TREE / "llama-pr/tools/ui/src/app.html")]:
        got, how = resolve(rel)
        if got != want:
            print(f"selftest: {rel} развёрнуто в {got}, ждали {want}")
            bad += 1
    if resolve("app.js")[0] == TREE / "docs" / "app.js":
        print("selftest: приоритет голых имён сломан - app.js уехал в docs")
        bad += 1
    ctrl = (TREE / "docs" / "app.js").read_text(encoding="utf-8", errors="replace").splitlines()
    if not TRIVIAL.match(ctrl[217]):
        print("selftest: контроль docs/app.js:218 больше не пустой - кейс перестал различать деревья")
        bad += 1
    # пин != диск: README_en.md между 9917395 и HEAD менялся на одну строку
    rev = lines_at_pin("harness", "README_en.md")
    disk = (TREE / "harness" / "README_en.md").read_text(encoding="utf-8", errors="replace").splitlines()
    if rev is None:
        print("selftest: git show harness/README_en.md на 9917395 ничего не вернул - режим --pin слепой")
        bad += 1
    elif rev == disk:
        print("selftest: пинный и дисковый README_en.md совпали построчно - читается диск, а не ревизия")
        bad += 1
    # движок на диске чист и ровно на 72fd5013: тут пин и диск обязаны сойтись
    eng = lines_at_pin("engine", "serve/server.py")
    eng_disk = (TREE / "engine" / "serve" / "server.py").read_text(encoding="utf-8", errors="replace").splitlines()
    if eng != eng_disk:
        print(f"selftest: engine/serve/server.py на пине {len(eng or [])} строк, на диске {len(eng_disk)} "
              "- либо рабочее дерево грязное, либо мерка врёт")
        bad += 1
    if lines_at_pin("harness", "net-takogo.py") is not None:
        print("selftest: выдуманный файл в пине дал строки вместо None"); bad += 1
    # файл, которого в пине нет, а на диске он есть, обязан дать «missing» с причиной про ревизию
    got, why = verdict("harness/config/strata-hauhaucs-iq4xs-64k.json", 1, pin=True)
    if got != "missing" or "9917395" not in why:
        print(f"selftest: нового конфига на пине нет, а вердикт {got} ({why})"); bad += 1
    print("selftest: OK, развёртка сокращений, приоритет голых имён, вердикты и чтение ревизий проверены"
          if bad == 0 else f"selftest: ПРОВАЛ кейсов {bad}")
    return 1 if bad else 0


def main():
    if "--selftest" in sys.argv:
        return selftest()
    text = DOC.read_text(encoding="utf-8")
    rows = []
    for mdn, line in enumerate(text.splitlines(), 1):
        for rel, num in ANCHOR.findall(line):
            if "." not in rel:
                continue
            kind = ("сокращение" if any(rel.startswith(p) for p in PRE)
                    else "явный путь" if "/" in rel else "голое имя")
            rows.append((rel, int(num), mdn, kind))
    by_kind = {}
    for row in rows:
        by_kind[row[3]] = by_kind.get(row[3], 0) + 1
    print("якорей всего: %d   из них %s" %
          (len(rows), ", ".join(f"{k} {v}" for k, v in sorted(by_kind.items()))))

    uniq = sorted({(rel, num) for rel, num, _, _ in rows})
    pin = "--pin" in sys.argv
    good, trivial, missing, moved = 0, [], [], []
    outside = sum(1 for rel, num in uniq
                  if pin and repo_of(resolve(rel)[0] or TREE)[0] is None)
    for rel, num in uniq:
        got, why = verdict(rel, num, pin)
        if pin:
            d, dwhy = verdict(rel, num)
            if d != got:
                moved.append((rel, num, d, got, why))
        if got == "ok":
            good += 1
        elif got == "trivial":
            trivial.append((rel, num, why))
        else:
            missing.append((rel, num, why))
    src = " / ".join(f"{r} {v}" for r, v in sorted(PIN.items()))
    print(f"уникальных координат: {len(uniq)}   содержательная строка {good}   "
          f"пустая/техсимволы {len(trivial)}   не найдено {len(missing)}"
          + (f"   [читается ревизия: {src}; вне этих репозиториев {outside} - там диск]"
             if pin else "   [читается диск]"))
    where = lambda rel, num: ", ".join(f"md:{m}" for r, n, m, _ in rows if r == rel and n == num)
    for rel, num, why in missing:
        print(f"  НЕ НАЙДЕНО   {rel}:{num}  ({where(rel, num)})  {why}")
    for rel, num, why in trivial:
        print(f"  ПУСТАЯ       {rel}:{num}  ({where(rel, num)})  {why}")
    if moved:
        print(f"\nсъехало относительно пина (диск <-> ревизия): {len(moved)}")
        for rel, num, d, p, why in moved:
            print(f"  {rel}:{num}  ({where(rel, num)})  на диске {d}, на пине {p}: {why}")
    if "--full" in sys.argv:
        for rel, num in uniq:
            print(f"  {rel}:{num}  {verdict(rel, num, pin)[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
