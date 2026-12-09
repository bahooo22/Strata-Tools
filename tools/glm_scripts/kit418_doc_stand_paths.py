"""Скан текстовых файлов комплекта тем же паттерном, что и гейт переносимости в pack_kit.ps1.

    python -X utf8 kit418_doc_stand_paths.py [корень репы ...]

Нужен перед тем, как вешать дешёвый гейт на шаг до компиляции: мерка обязана знать, сколько
находок даёт здоровое дерево, иначе красное «2 находки» неотличимо от красного «паттерн дырявый».
Паттерн берётся из самого pack_kit.ps1, а не переписывается: вторая копия сигнатуры и есть тот
дефект, из-за которого прежний набор молчал на прямых слэшах.

Перечень — отслеживаемые git'ом файлы (git ls-files), а не rglob по дереву: в дереве сборки
лежат CMakeCache и build-trace, они в архив не попадают и находки на них — шум мерки, не дефект.
"""
from __future__ import annotations

import pathlib
import re
import subprocess
import sys

ENGINE = pathlib.Path("C:/Projects/Strata-3060Ti/engine")
KIT = ENGINE / "packaging" / "kit"
CI = KIT / "ci"
TEXT_EXT = {".py", ".ps1", ".bat", ".json", ".md", ".txt", ".cmd"}


def pattern() -> re.Pattern[str]:
    src = (CI / "pack_kit.ps1").read_text(encoding="utf-8")
    m = re.search(r"\$STAND_PATH_RE = '([^']+)'", src)
    if not m:
        print("в pack_kit.ps1 нет строки $STAND_PATH_RE - паттерн не снят, проверка не состоялась")
        raise SystemExit(2)
    raw = m.group(1)
    # PS-стрина в одинарных кавычках буквальные: '[\\/]' - это класс из бэклэша и слэша,
    # и в Python то же самое. Прежняя замена '\/' на '/' съедала обратную косую черту, и
    # зеркало молчало на 'C:\x' - то есть было слабее гейта, который оно зеркалит.
    return re.compile(raw)


def tracked(root: pathlib.Path) -> list[pathlib.Path]:
    out = subprocess.run(["git", "-C", str(root), "ls-files", "-z"],
                         capture_output=True, text=True, check=True)
    names = [n for n in out.stdout.split("\0") if n]
    if not names:
        print("%s: git ls-files пуст - проверка не состоялась" % root)
        raise SystemExit(2)
    return [root / n for n in names
            if pathlib.Path(n).suffix.lower() in TEXT_EXT and (root / n).is_file()]


def selftest(rx: re.Pattern[str]) -> int:
    # Саботаж в отдельном git-дереве: без него зелёный снимок неотличим от дырявого паттерна.
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)
        bad = root / "README.bad.md"
        good = root / "README.ok.md"
        bad.write_text("Скрипт: C:\\Projects\\Strata-3060Ti\\engine\\kit\\run.ps1\n",
                       encoding="utf-8")
        good.write_text("Скрипт: packaging\\kit\\run.ps1\n", encoding="utf-8")
        for f in (bad, good):
            subprocess.run(["git", "-C", str(root), "add", f.name], check=True,
                           capture_output=True)
        files = tracked(root)
        hits = {f.name for f in files if any(rx.search(ln) for ln in
                f.read_text(encoding="utf-8").splitlines())}
        if len(files) != 2:
            print("selftest: в саботаж-дереве видно %d файлов из 2 - мерка слепа" % len(files))
            return 1
        if hits != {"README.bad.md"}:
            print("selftest: находки %s вместо README.bad.md" % sorted(hits))
            return 1
        # Категории: относительный перечень с абсолютным KIT не различает ci и комплект.
        probe = root / "packaging" / "kit" / "run.ps1"
        probe_ci = root / "packaging" / "kit" / "ci" / "build_kit.ps1"
        got = (category(root, probe), category(root, probe_ci), category(root, bad))
        if got != ("под packaging/kit", "в ci", "вне packaging/kit"):
            print("selftest: категории %s" % (got,))
            return 1
    print("selftest: OK (2 файла видно, 1 находка, чистый не помечен)")
    return 0


def category(root: pathlib.Path, f: pathlib.Path) -> str:
    # Разбор по каталогам, а не по списку манифеста: вторая копия перечня и есть тот дефект,
    # который гейт закрывает. Перечень меряет сам pack_kit - здесь только контекст дерева.
    # Каталог строится от снимаемого корня и сравнивается абсолютными родителями: у
    # относительных parents абсолютный KIT не живёт никогда, и ci сливался с комплектом.
    kit = root / "packaging" / "kit"
    if (kit / "ci") in f.parents:
        return "в ci"
    if kit in f.parents:
        return "под packaging/kit"
    return "вне packaging/kit"


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest(pattern())
    roots = [pathlib.Path(p) for p in sys.argv[1:] if not p.startswith("--")] or [ENGINE]
    rx = pattern()
    print("паттерн:", rx.pattern)
    counts = {"под packaging/kit": 0, "в ci": 0, "вне packaging/kit": 0}
    for root in roots:
        files = tracked(root)
        print("== %s: отслеживаемых текстовых файлов %d" % (root, len(files)))
        for f in files:
            try:
                t = f.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                print("%s: читается не как UTF-8 - мерка бы упала" % f.name)
                continue
            hits = [ln.strip() for ln in t.splitlines() if rx.search(ln)]
            if hits:
                cat = category(root, f)
                rel = str(f.relative_to(root)).replace("\\", "/")
                print("%-52s %-16s %d" % (rel, cat, len(hits)))
                for h in hits[:2]:
                    print("      %s" % h[:110])
                counts[cat] += 1
    print("файлов с находками по категориям:", counts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
