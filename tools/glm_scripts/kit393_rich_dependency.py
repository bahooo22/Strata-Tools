"""Мера: нужен ли rich/textual на пути импорта serve.server, или они только в CLI-морде.

Решает пункт 2 задачи #361 («проверить цепочку и решить, входят ли они в обязательный набор»).
Первичники цепочки: serve/server.py:8049 (ленивый `from strata_cli.client import normalize_legacy`),
strata_control/benchmarking.py:15-17 (`from strata_cli.cli import _launch_plan, _source`),
strata_cli/cli.py:27 (`from strata_cli import monitor_commands, tune_commands`),
strata_cli/monitor_commands.py:219 (ленивый `from strata_cli.monitor import MonitorApp`).

Способ: блокировщик импорта по meta_path не даёт загрузиться ни rich, ни textual (и их подмодулям),
после чего импортируется serve.server. Три исхода различаются ЯВНО:
  EAGER     - импорт serve.server упал именно на rich/textual -> пакет обязан быть в вендоре;
  CLEAN     - serve.server импортирован, блокировка не сработала -> на старте не нужны;
  BROKEN    - упал по другой причине -> проверка не состоялась (rc=2), вывод не даётся.
Дополнительно меряется та же блокировка на `import strata_cli.cli`: если там EAGER, а в serve.server
CLEAN, значит зависимость живёт в отложенной ветке (bench/monitor) и в комплект её надо класть
только вместе с этими командами.

Коды выхода: 0 - вывод дан, 2 - проверка не состоялась.
"""
import importlib
import importlib.abc
import importlib.machinery
import sys
import traceback
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path.cwd()
# serve/ и strata_cli/ - пакеты верхнего уровня от корня дерева; скрипт живёт в E:\tmp, поэтому
# рабочий каталог в sys.path сам не появляется (именно он дал ложный BROKEN на первом прогоне).
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

BLOCKED = ("rich", "textual")


class Blocker(importlib.abc.MetaPathFinder):
    def __init__(self):
        self.hits = []

    def find_spec(self, fullname, path=None, target=None):
        root = fullname.split(".")[0]
        if root in BLOCKED:
            self.hits.append(fullname)
            raise ImportError(f"blocked by measure: {fullname}")
        return None


def probe(name):
    blocker = Blocker()
    for mod in list(sys.modules):
        if mod.split(".")[0] in BLOCKED or mod == name or mod.startswith(name + "."):
            del sys.modules[mod]
    sys.meta_path.insert(0, blocker)
    try:
        importlib.import_module(name)
        outcome = "CLEAN" if not blocker.hits else "LAZY-HIT"
        err = ""
    except ImportError as exc:
        outcome = "EAGER" if str(exc).startswith("blocked by measure") else "BROKEN"
        err = f"{type(exc).__name__}: {exc}"
    except BaseException as exc:
        outcome = "BROKEN"
        err = f"{type(exc).__name__}: {exc}"
    finally:
        sys.meta_path.remove(blocker)
    if outcome == "BROKEN":
        err += "\n" + "".join(traceback.format_exc().splitlines(True)[-6:])
    return outcome, blocker.hits, err


def main():
    if sys.version_info < (3, 10):
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нужен Python 3.10+, получен %s" % sys.version.split()[0])
        return 2
    print("python: %s" % sys.executable)
    print("версия: %s" % sys.version.split()[0])
    for pkg in BLOCKED:
        try:
            importlib.import_module(pkg)
            print("пакет %s в этом интерпретаторе: ЕСТЬ" % pkg)
        except BaseException as exc:
            print("пакет %s в этом интерпретаторе: НЕТ (%s)" % (pkg, type(exc).__name__))
    broken = 0
    verdicts = {}
    for target in ("serve.server", "strata_cli.cli"):
        outcome, hits, err = probe(target)
        verdicts[target] = outcome
        print("\n== %s с заблокированными %s ==" % (target, "/".join(BLOCKED)))
        print("   исход: %s   попыток загрузки: %s" % (outcome, hits if hits else "нет"))
        if err:
            for line in err.splitlines():
                print("   | %s" % line)
        if outcome == "BROKEN":
            broken += 1
    print("\n=== сводка ===")
    print("serve.server: %s ; strata_cli.cli: %s" % (verdicts["serve.server"], verdicts["strata_cli.cli"]))
    if broken:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %d прогон(ов) упали по посторонней причине" % broken)
        return 2
    if verdicts["serve.server"] == "EAGER":
        print("ВЫВОД: rich/textual нужны на старте сервера -> обязанный вендорский набор")
    elif verdicts["serve.server"] == "LAZY-HIT":
        print("ВЫВОД: на старте сервера блокировка всё же трогалась - см. список попыток выше")
    else:
        if verdicts["strata_cli.cli"] in ("EAGER", "LAZY-HIT"):
            print("ВЫВОД: serve.server не требует rich/textual; зависимость живёт в strata_cli.cli "
                  "(bench/monitor) - в обязательный набор сервера НЕ входит")
        else:
            print("ВЫВОД: ни сервер, ни CLI не требуют rich/textual при импорте")
    return 0


if __name__ == "__main__":
    sys.exit(main())
