"""Проверяет якоря «файл:строка» из Markdown по настоящему дереву.

Зачем: в сравнении webui и в отчётах ссылки вида `gw/server.py:451` устаревают молча — файл растёт, строка
уезжает, и читатель получает правдоподобную, но ложную координату. Мерка перебирает допустимые корни
(условные префиксы авторов разворачиваются в реальные пути) и печатает фактическую строку: пустая строка,
одна скобка или «продолжение комментария» — повод пометить якорь сомнительным.

    python -X utf8 check_md_anchors.py <md-файл> [--only-bad]

Саботаж-контроль: --sabotage проверяет саму мерку на трёх заведомо неверных якорях (нет файла, строка за
концом файла, несуществующий путь) и ждёт rc=1.
"""
import os
import re
import sys

ANCHOR = re.compile(r"([\w\-.\\/]+\.(?:py|js|css|html|cu|cuh|cpp|hpp|h|json|bat|md))(?::|-)(\d{1,6})")
SUSPICIOUS = re.compile(r"^[\s)\]}]*(?:[()\{\}\];,.]+[\s]*)$")
SKIP = ("build", ".venv", "node_modules", "__pycache__", "dist", "logs", "models", "tmp", ".git")

# Корни, в которых авторы документов имеют в виду файлы; порядок = приоритет при совпадении имён.
ROOTS = [
    r"C:\Projects\Strata-3060Ti\harness",
    r"C:\Projects\Strata-3060Ti\engine\serve",
    r"C:\Projects\Strata-3060Ti\engine\src",
    r"C:\Projects\Strata-3060Ti\engine\include",
    r"C:\Projects\Strata-3060Ti\engine",
    r"C:\Projects\Strata-3060Ti\llama-pr\tools",
    r"C:\Projects\Strata-3060Ti\llama-pr",
    r"C:\Projects\Strata-3060Ti\llama.cpp\tools",
    r"C:\Projects\Strata-3060Ti\docs",
]


def index(roots):
    """Имя файла (в нижнем регистре) -> список полных путей: обход заданных корней с вырезанием мусора."""
    by_name = {}
    for root in roots:
        if not os.path.isdir(root):
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in SKIP and not d.startswith("build-")]
            for f in filenames:
                by_name.setdefault(f.lower(), []).append(os.path.join(dirpath, f))
    return by_name


# Авторы документов пишут условные префиксы; без их разворота мерка выбирает одноимённый файл из другого
# дерева и рисует ложную поломку.
PREFIX = {
    "gw": r"C:\Projects\Strata-3060Ti\harness\gateway",
    "web": r"C:\Projects\Strata-3060Ti\engine\serve\web",
    "ui": r"C:\Projects\Strata-3060Ti\llama-pr\tools\ui",
    "harness": r"C:\Projects\Strata-3060Ti\harness",
    "docs": r"C:\Projects\Strata-3060Ti\docs",
    "scripts": r"C:\Projects\Strata-3060Ti\harness\scripts",
    "serve": r"C:\Projects\Strata-3060Ti\engine\serve",
    "src": r"C:\Projects\Strata-3060Ti\engine\src",
}


def pick(name, by_name):
    """Полный путь якоря: префиксная карта -> точное окончание -> любое совпадение по имени.

    Возвращает (путь, число кандидатов): больше одного кандидата — путь помечается знаком вопроса, потому
    что якорь мог смотреть в другой одноимённый файл.
    """
    rel = name.replace("\\", "/").lower()
    parts = rel.split("/")
    seg = parts[0]
    if len(parts) > 1 and seg in PREFIX:
        direct = os.path.join(PREFIX[seg], *parts[1:])
        if os.path.isfile(direct):
            return direct, 1
    base = parts[-1]
    cands = by_name.get(base, [])
    if not cands:
        return None, 0
    tail = "/".join(parts[-2:])
    scored = []
    for c in cands:
        low = c.replace("\\", "/").lower()
        if low.endswith("/" + rel) or low == rel:
            scored.append((0, c))
        elif len(parts) > 1 and low.endswith("/" + tail):
            scored.append((1, c))
        else:
            scored.append((2, c))
    scored.sort()
    return scored[0][1], len(scored)


def check(text, by_name):
    cache = {}
    rows = []
    seen = set()
    for lineno, row in enumerate(text.splitlines(), 1):
        for m in ANCHOR.finditer(row):
            name, start = m.group(1), int(m.group(2))
            key = (name, start)
            if key in seen:
                continue
            seen.add(key)
            if key not in cache:
                path, ncand = pick(name, by_name)
                if path is None:
                    status, shown = "нет файла", ""
                else:
                    src = open(path, encoding="utf-8", errors="replace").read().splitlines()
                    if start > len(src):
                        status, shown = "строки нет", "%s (%d строк)" % (path, len(src))
                    else:
                        raw = src[start - 1].strip()
                        shown = raw[:100]
                        status = "сомнительно" if (not raw or SUSPICIOUS.match(raw)) else "ок"
                        if ncand > 1:
                            status += "?"
                cache[key] = (status, shown, path or "")
            status, shown, path = cache[key]
            rows.append((status, name, start, lineno, shown, path))
    return rows


def main(argv):
    if "--sabotage" in argv:
        by_name = index(ROOTS)
        bad = ("нет-такого-файла.py:10", "gw/server.py:999999", "zzz/deep/missing.js:5")
        text = "\n".join("- якорь %s" % b for b in bad)
        rows = check(text, by_name)
        for r in rows:
            print("подлог: %-12s %s" % (r[0], r[1]))
        good = sum(1 for r in rows if r[0].startswith("ок"))
        print("поймано %d из %d подлогов" % (len(rows) - good, len(rows)))
        return 0 if good == 0 else 1
    md = argv[0]
    only_bad = "--only-bad" in argv
    by_name = index(ROOTS)
    rows = check(open(md, encoding="utf-8", errors="replace").read(), by_name)
    stats = {}
    for status, name, start, lineno, shown, path in rows:
        stats[status] = stats.get(status, 0) + 1
        if only_bad and status == "ок":
            continue
        print("%-12s %-30s md:%-5d <- %s | %s" % (status, name + ":" + str(start), lineno,
                                                 path.replace("C:\\Projects\\Strata-3060Ti\\", ""), shown))
    print("\nякорей: %d; %s" % (len(rows), ", ".join("%s %d" % kv for kv in sorted(stats.items()))))
    return 0 if not any(k in stats for k in ("нет файла", "строки нет")) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
