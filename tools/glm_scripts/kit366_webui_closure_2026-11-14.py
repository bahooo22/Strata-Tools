"""Замыкание импортов веб-сервера Страты: какие файлы и какие сторонние пакты нужны комплекту.

Носитель чисел для манифеста portable-комплекта (задача 361): веб-морду Страты держит
serve/server.py, и в архив обязаны попасть ВСЕ модули, которые он тянет за собой, иначе на
чужой машине сервер падает с ModuleNotFoundError уже после загрузки модели.

Разбор - по AST, как в существующем контроле tests/terminal/test_monitor_bundle.py:286-306
(тот же класс: список SOURCES обязан не отставать от реального замыкания). Для каждой
сторонней зависимости печатается режим вызова: «на уровне модуля» (упадёт при импорте),
«лениво» (внутри функции - может не понадобиться) и «в try» (graceful fallback).

Две ветки, без которых список для архива занижен:
 - относительные импорты (`from . import x`, `from .sub.c import y`) резолвятся по пакету
   текущего модуля: прежний обход отбрасывал level и терял целые файлы;
 - префиксы идут в замыкание вместе с листом: `import a.b.c` исполняет a/__init__.py и
   a/b/__init__.py, иначе сервер падает на пустом месте.

Только чтение репы; --selftest пишет фикстуру во временный каталог.
Вердикт: 0 = замыкание снято, 1 = есть неразрешённые свои модули, 2 = проверка не состоялась.
"""
from __future__ import annotations

import argparse
import ast
import pathlib
import sys
import tempfile

DEFAULT_ROOT = r"C:\Projects\Strata-3060Ti\engine"
ENTRY = "serve.server"
OWN_PKGS = ("serve", "tools", "strata_control", "strata_cli")
# Свои модули вне пакетов комплекта: serve/server.py:62 добавляет ROOT/tools в sys.path.
ROOT_TOOLS = ("strata_tokenizer", "gguf_reader", "calibrate")


def to_file(root: pathlib.Path, mod: str) -> str | None:
    """Путь файла модуля относительно корня репы или None, если файла нет.

    serve/server.py:62 добавляет в sys.path ROOT/tools, поэтому безымянный модуль вроде
    strata_tokenizer живёт не в корне, а в tools/ - без этой ветки замыкание теряет ровно
    тот файл, который нужен для извлечения токенизатора.
    """
    p = mod.replace(".", "/")
    cands = [p + ".py", p + "/__init__.py"]
    if "." not in mod:
        cands += ["tools/" + p + ".py"]
    for cand in cands:
        if (root / cand).is_file():
            return cand
    return None


def to_mod(path: str) -> str:
    return path.removesuffix(".py").replace("/", ".").removesuffix(".__init__")


def is_own(mod: str, pkgs=OWN_PKGS, tools=ROOT_TOOLS) -> bool:
    top = mod.split(".")[0]
    return top in pkgs or top in tools


def expand(mod: str) -> list[str]:
    """Модуль со всеми префиксами: import a.b.c исполняет a, a.b и a.b.c."""
    parts = mod.split(".")
    return [".".join(parts[: i + 1]) for i in range(len(parts))]


def package_of(mod: str, path: str) -> str:
    """Пакет, где живёт модуль: у __init__.py это сам модуль, у прочих - родитель."""
    return mod if path.endswith("__init__.py") else mod.rpartition(".")[0]


def classify(tree: ast.AST, pkg: str):
    """Группы импортов: (кандидаты, ленивый ли, в try ли, вид оператора).

    Группа, а не одно имя: `from x import y` по AST не говорит, модуль y или имя внутри x,
    поэтому кандидатов несколько, а в замыкание берутся все, что существуют как файлы.
    """
    groups: list[tuple[list[str], bool, bool, str]] = []

    def rel_base(level: int) -> str | None:
        parts = pkg.split(".") if pkg else []
        cut = len(parts) - (level - 1)
        return ".".join(parts[:cut]) if cut >= 0 else None

    def walk(node, in_func=False, in_try=False):
        for ch in ast.iter_child_nodes(node):
            if isinstance(ch, ast.Try):
                for sub in list(ch.body) + list(ch.finalbody) + list(ch.orelse):
                    walk(sub, in_func, True)
                for h in ch.handlers:
                    walk(h, in_func, True)
                continue
            if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                walk(ch, True, in_try)
                continue
            if isinstance(ch, ast.Import):
                groups.append(([a.name for a in ch.names], in_func, in_try, "абсолют import"))
            elif isinstance(ch, ast.ImportFrom) and (ch.level or ch.module):
                names = [a.name for a in ch.names if a.name != "*"]
                if ch.level:
                    kind = f"относит level={ch.level}"
                    base = rel_base(ch.level)
                    if base is None:
                        groups.append(([], in_func, in_try, f"битый {kind}"))
                        walk(ch, in_func, in_try)
                        continue
                    stem = f"{base}.{ch.module}" if ch.module else base
                else:
                    kind, stem = "абсолют from", ch.module
                if ch.module:
                    cands = [stem] + [f"{stem}.{n}" for n in names]
                else:
                    cands = [f"{stem}.{n}" for n in names]
                groups.append((cands, in_func, in_try, kind))
            walk(ch, in_func, in_try)

    walk(tree)
    return groups


def closure(root: pathlib.Path, entry: str, pkgs=OWN_PKGS, tools=ROOT_TOOLS):
    """(файлы замыкания, сторонние пакеты, неразрешённые группы, счётчики групп).

    Группа разрешается целиком, а не по одному имени: `from x import y` даёт и x, и x.y, и
    существование хотя бы одного файла закрывает группу. Отсюда два следствия, без которых
    съёмка врёт:
     - имя-атрибут (`from .sub.c import thing`, где c есть, а thing - функция) не считается
       потерей, иначе список неразрешённых тонет в ложных находках;
     - сторона - это группа, НИЧЕГО не разрешившая в репе: файлов jinja2/regex в репе нет,
       и прежнее «для каждого найденного файла» не печатало бы ни одной сторонней зависимости.
    """
    seen: set[str] = set()
    unresolved: list[str] = []
    ext_all: dict[str, list[tuple[str, str, str]]] = {}
    rel_count = abs_count = 0

    stack = expand(entry)
    while stack:
        mod = stack.pop()
        f = to_file(root, mod)
        if f is None or f in seen:
            continue
        seen.add(f)
        src = (root / f).read_text(encoding="utf-8", errors="replace")
        for cands, lazy, in_try, kind in classify(ast.parse(src), package_of(mod, f)):
            if kind.startswith("относит"):
                rel_count += 1
            elif kind.startswith("абсолют"):
                abs_count += 1
            closed = [c for c in cands if to_file(root, c)]
            files = sorted({m for c in closed for m in expand(c) if to_file(root, m)})
            mode = "лениво" if lazy else "на уровне модуля"
            guard = "в try" if in_try else "без try"
            if closed:
                stack.extend(files)
                continue
            if kind.startswith("битый"):
                unresolved.append(f"{f}: {kind}")
                continue
            tops = sorted({c.split(".")[0] for c in cands})
            internal = kind.startswith("относит") or any(is_own(t, pkgs, tools) for t in tops)
            external = [t for t in tops
                        if t not in sys.stdlib_module_names and not t.startswith("_")]
            if internal:
                unresolved.append(f"{f}: {kind} -> {', '.join(cands)}")
            else:
                for t in external:
                    ext_all.setdefault(t, []).append((f, mode, guard))

    return seen, ext_all, unresolved, rel_count, abs_count


def report(root: pathlib.Path, entry: str) -> int:
    seen, ext_all, unresolved, rel_count, abs_count = closure(root, entry)
    total = sum((root / x).stat().st_size for x in seen)
    print(f"вход: репа {root}, точка входа {entry}")
    print(f"замыкание: файлов={len(seen)} байт={total} групп: относит={rel_count} абсол={abs_count}")
    for x in sorted(seen):
        print(f"  {x} ({(root / x).stat().st_size} Б)")

    print(f"\nСТОРОННИЕ пакеты: {len(ext_all)}")
    for k in sorted(ext_all, key=lambda n: (-sum("на уровне" in r for r in ext_all[n]), n)):
        rows = ext_all[k]
        hard = [r for r in rows if r[1] == "на уровне модуля" and r[2] == "без try"]
        print(f"  {k}: всего={len(rows)} твёрдых={len(hard)}")
        for r in rows[:4]:
            print(f"      {r[0]}  {r[1]}  {r[2]}")
    if unresolved:
        print(f"\nНЕРАЗРЕШЁННЫЕ группы ({len(unresolved)}):")
        for x in sorted(unresolved):
            print(f"  {x}")
    print("\nЗАМЫКАНИЕ OK" if not unresolved else "\nЗАМЫКАНИЕ: есть неразрешённые модули")
    return 1 if unresolved else 0


FIXTURE = {
    "pkg/__init__.py": "",
    "pkg/a.py": "from . import b\nimport requests\n",
    "pkg/b.py": "from .sub.c import thing\n\n\ndef f():\n    from .late import helper\n",
    "pkg/sub/__init__.py": "",
    "pkg/sub/c.py": "from ..a import x\n",
    "pkg/late.py": "import numpy\n",
}
FIXTURE_WANT = sorted(FIXTURE)


def selftest() -> int:
    """Зелёный прогон только когда относительные импорты и префиксы реально дают файлы.

    Прежний обход (level отбрасывался) на фикстуре видит один pkg/a.py, то есть контроль
    краснеет ровно на том дефекте, из-за которого архив выходил неполным.
    """
    bad = 0
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        for rel, text in FIXTURE.items():
            dst = root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(text, encoding="utf-8")

        seen, ext, unres, rel_count, abs_count = closure(root, "pkg.a")
        print(f"самопроверка: вход: фикстура файлов={len(FIXTURE)}, точка входа pkg.a")
        print(f"  файлов={len(seen)} групп: относит={rel_count} абсол={abs_count}")
        print(f"  ожидалось: {FIXTURE_WANT}")
        print(f"  получилось: {sorted(seen)}")
        print(f"  сторонние: {sorted(ext)}, неразрешённых: {len(unres)}")
        if seen != set(FIXTURE_WANT):
            print("  [SELFTEST FAIL] относительные импорты и префиксы не разворачиваются в файлы")
            bad = 1
        if sorted(ext) != ["numpy", "requests"]:
            print("  [SELFTEST FAIL] сторонние пакеты сняты неполно")
            bad = 1
        if unres:
            print("  [SELFTEST FAIL] на здоровой фикстуре есть неразрешённые группы")
            bad = 1

        # краснеющий контроль: битый относительный импорт обязан дать неразрешённую группу
        (root / "pkg" / "a.py").write_text("from . import nosuch\n", encoding="utf-8")
        _s, _e, unres2, _r, _a = closure(root, "pkg.a")
        print(f"  саботаж (относительный импорт в несуществующий модуль): неразрешённых={len(unres2)}")
        for x in unres2:
            print(f"    {x}")
        if not unres2:
            print("  [SELFTEST FAIL] саботаж не пойман - мера не различает неполное замыкание")
            bad = 1
    print("\nSELFTEST OK" if not bad else "\nSELFTEST: контроль не состоялся")
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=DEFAULT_ROOT)
    ap.add_argument("--entry", default=ENTRY)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    root = pathlib.Path(args.root)
    entry_file = (root / args.entry.replace(".", "/")).with_suffix(".py")
    if not entry_file.is_file():
        print(f"[NOT MEASURED] нет {entry_file} - замыкание снимать не с чего")
        return 2
    return report(root, args.entry)


if __name__ == "__main__":
    sys.exit(main())
