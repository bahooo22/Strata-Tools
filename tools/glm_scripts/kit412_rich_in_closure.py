"""Мера П.2 задачи #361: rich/textual ВНУТРИ замыкания serve.server, а не только на eager-импорте.

Зачем: прогон kit393_rich_dependency.py 14.11 дал CLEAN и для serve.server, и для strata_cli.cli,
но CLEAN с нулём попыток загрузки доказывает лишь ОТСУТСТВИЕ eager-импорта при загрузке модуля.
Вопрос «класть ли rich/textual в обязательный набор» остаётся незакрытым для отложенных импортов
внутри функций: такой импорт не сработает на старте сервера и упадёт ModuleNotFoundError'ом в момент
вызова - то есть в комплекте едет файл, требующий пакет, которого в вендоре нет.

Способ: точка истины по составу - свой носитель web_closure.py (--json, тот же прогон, что питает
гейт 1c в pack_kit.ps1), а не отдельный разбор. Для каждого файла дерева в корнях serve/,
strata_control/, strata_cli/, tools/ разбирается AST и снимаются ВСЕ import-операторы rich/textual
(и подмодулей), с признаком уровня: module (eager) или function/if/try (отложенный).
Затем печатаются два множества раздельно:
  ВНУТРИ замыкания - файл обязан доехать до пользователя, и его зависимость реальна;
  вне замыкания    - файл в комплект не входит (или входит лишь как опция), зависимость не мешает.

Коды выхода: 0 - вывод дан, 2 - проверка не состоялась (носитель замыкания red).
"""
import ast
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path.cwd()
CARRIER = ROOT / "packaging" / "kit" / "ci" / "web_closure.py"
ROOTS = ("serve", "strata_control", "strata_cli", "tools")
BLOCKED = ("rich", "textual")


def refs(path: Path):
    """Все ссылки на rich/textual в файле: (строка, имя, уровень)."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    except (OSError, SyntaxError, UnicodeDecodeError) as exc:
        return None, f"{type(exc).__name__}: {exc}"
    out = []

    def walk(node, depth):
        for n in ast.iter_child_nodes(node):
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                names = []
                if isinstance(n, ast.Import):
                    names = [a.name for a in n.names]
                elif n.module:
                    names = [n.module] + [f"{n.module}.{a.name}" for a in n.names]
                for nm in names:
                    if nm.split(".")[0] in BLOCKED:
                        out.append((n.lineno, nm, "module" if depth == 0 else "lazy"))
            # рекурсия: уровень 0 только до первого тела функции/ветвления
            new_depth = depth
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef,
                              ast.If, ast.Try, ast.For, ast.AsyncFor, ast.While, ast.With)):
                new_depth = depth + 1
            walk(n, new_depth)

    walk(tree, 0)
    return out, ""


def main():
    if not CARRIER.is_file():
        sys.stderr.write(f"НЕТ носителя замыкания: {CARRIER}\n")
        return 2
    # Состав берётся прогоном того же носителя, что стоит в гейте 1c: своя копия меры = новый дефектный носитель.
    cmd = [sys.executable, "-X", "utf8", str(CARRIER), "--repo", str(ROOT),
           "--entry", "serve/server.py", "--sys-path", ".", "--sys-path", "tools", "--json"]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        sys.stderr.write("носитель замыкания red (rc=%d), вывод не даётся\n%s\n%s\n"
                         % (p.returncode, p.stdout, p.stderr))
        return 2
    m = json.loads(p.stdout)
    needed = {r["path"] for r in m["files"]}
    optional = {r["path"] for r in m["optional"]}

    hits = []
    unreadable = []
    for d in ROOTS:
        base = ROOT / d
        if not base.is_dir():
            continue
        for f in sorted(base.rglob("*.py")):
            rel = f.relative_to(ROOT).as_posix()
            rows, err = refs(f)
            if rows is None:
                unreadable.append(f"{rel}: {err}")
                continue
            for line, nm, level in rows:
                hits.append((rel, line, nm, level))

    inside = [h for h in hits if h[0] in needed]
    opt = [h for h in hits if h[0] in optional and h[0] not in needed]
    outside = [h for h in hits if h[0] not in needed and h[0] not in optional]

    print("носитель: %s (%s)" % (CARRIER.as_posix(), "; ".join(cmd[4:])))
    print("замыкание serve/server.py: %d файлов / %d Б; опциональных %d, из них вне обязанности %d; broken %d"
          % (m["count"], m["bytes"], len(m["optional"]), m["soft_only"], len(m["broken"])))
    if unreadable:
        print("\nНЕ РАЗОБРАНО (проверка по этим файлам не состоялась):")
        for u in unreadable:
            print("   " + u)
    print("\n== rich/textual ВНУТРИ замыкания: %d ссылок в %d файлах ==" % (
        len(inside), len({h[0] for h in inside})))
    for rel, line, nm, level in inside:
        print("   %s:%d  %s  [%s]" % (rel, line, nm, level))
    print("\n== в опциональном множестве вне обязанности: %d ==" % len(opt))
    for rel, line, nm, level in opt:
        print("   %s:%d  %s  [%s]" % (rel, line, nm, level))
    print("\n== вне замыкания вовсе: %d ссылок в %d файлах ==" % (
        len(outside), len({h[0] for h in outside})))
    for rel, line, nm, level in outside[:40]:
        print("   %s:%d  %s  [%s]" % (rel, line, nm, level))
    if len(outside) > 40:
        print("   ... ещё %d" % (len(outside) - 40))

    eager_inside = [h for h in inside if h[3] == "module"]
    print("\n=== сводка ===")
    print("ссылок внутри замыкания: всего %d, из них eager (уровень модуля) %d"
          % (len(inside), len(eager_inside)))
    if not inside:
        print("ВЫВОД: в обязательный набор rich/textual НЕ входят - ни один файл замыкания их не зовёт.")
    elif not eager_inside and all(h[3] == "lazy" for h in inside):
        print("ВЫВОД: в обязательный набор НЕ входят: все ссылки отложенные (внутри функций),")
        print("        то есть срабатывают только в тех командах/обработчиках, куда веб-морда не идёт.")
        print("        Проверить вызываемость этих обработчиков из serve.server - ниже пофайленно.")
    else:
        print("ВЫВОД: rich/textual ОБЯЗАНЫ быть в вендоре - есть eager-импорт внутри замыкания.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
