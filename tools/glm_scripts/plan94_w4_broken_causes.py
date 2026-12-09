"""#94 W4: причины 46 битых целей ссылок на живом каноне.

Мера не изобретает разрешение путей: она повторяет форму гейта (`build_manifest.py --check-links`)
и классифицирует каждую строку «БИТАЯ ЦЕЛЬ» по четырём признакам, чтобы площадь W4 стала числом,
а не списком.

Вызов: python -X utf8 plan94_w4_broken_causes.py [--log ФАЙЛ] [--docs КАНОН] [--json ВЫХОД]
"""
import argparse
import collections
import json
import os
import re
import sys

DEFAULT_DOCS = r"C:/Projects/Strata-3060Ti/docs"
DEFAULT_LOG = os.path.join(DEFAULT_DOCS, "..", "tmp", "plan94-n", "w4-broken", "checklinks-r35.out")
RE_LINE = re.compile(r"^БИТАЯ ЦЕЛЬ: (.+?) -> (.*)$")
NOT_PATH = {"url", "downloads", "mailto", "http", "https", "#"}


def norm(p):
    return p.replace("\\", "/").lower()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", default=DEFAULT_LOG)
    ap.add_argument("--docs", default=DEFAULT_DOCS)
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    docs = os.path.abspath(args.docs)
    lines = [l for l in open(args.log, encoding="utf-8", errors="replace").read().splitlines()
             if l.startswith("БИТАЯ ЦЕЛЬ")]
    if not lines:
        print("СБОЙ: в логе нет строк «БИТАЯ ЦЕЛЬ» — проверка не состоялась", file=sys.stderr)
        return 2

    # индекс базовых имён всех документов канона: имя -> список путей
    by_name = collections.defaultdict(list)
    for root, dirs, files in os.walk(docs):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules", ".pytest_cache", "__pycache__")]
        for fn in files:
            by_name[norm(fn)].append(os.path.relpath(os.path.join(root, fn), docs).replace("\\", "/"))

    classes = collections.Counter()
    detail = collections.defaultdict(list)
    for line in lines:
        src, target = RE_LINE.match(line).groups()
        src, target = src.strip(), target.strip()
        if target in NOT_PATH or not re.search(r"[./]", target):
            key = "не путь в скобках (токен вместо цели)"
        elif target.startswith("…") or "…" in target:
            key = "адрес обрезан многоточием в теле статьи"
        elif target.startswith(("http://", "https://", "mailto:")):
            key = "полный внешний адрес (гейт не обязан считать битым)"
        else:
            clean = target.split("#", 1)[0]
            base = os.path.normpath(os.path.join(os.path.dirname(src), clean)).replace("\\", "/")
            if os.path.isfile(os.path.join(docs, base)):
                key = "разошлось с гейтом: файл существует"
            elif not base.startswith(("../", "..")) and os.path.isfile(os.path.normpath(os.path.join(
                    os.path.dirname(os.path.dirname(docs)), base))):
                key = "разошлось с гейтом: файл существует"
            else:
                cands = by_name.get(norm(os.path.basename(clean)), [])
                if cands:
                    key = "есть под тем же именем в другом месте"
                elif by_name.get(norm(os.path.basename(clean)).replace(".en.", ".md")) or \
                        by_name.get(norm(os.path.basename(clean)).replace(".ru.", ".md")):
                    key = "есть в другой локали"
                else:
                    key = "цели нет в каноне нигде"
        classes[key] += 1
        detail[key].append((src, target))

    print("строк гейта: %d" % len(lines))
    for k, n in classes.most_common():
        print("  %-44s %3d" % (k, n))
    print("файлов-источников с битыми целями: %d" % len({s for v in detail.values() for s, _t in v}))
    top = collections.Counter(s for v in detail.values() for s, _t in v)
    print("топ-6 источников:", ", ".join("%s (%d)" % (p.split("/")[-1][:40], n) for p, n in top.most_common(6)))
    for k in ("разошлось с гейтом: файл существует", "есть под тем же именем в другом месте",
              "полный внешний адрес (гейт не обязан считать битым)"):
        for s, t in detail.get(k, [])[:5]:
            print("  %s | %s -> %s" % (k, s, t))
    if classes.get("разошлось с гейтом: файл существует"):
        print("ВНИМАНИЕ: часть целей гейт считает битыми при существующем файле — дефект меры, не контента")
    if args.json:
        with open(args.json, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"log": args.log, "docs": docs, "total": len(lines),
                       "classes": dict(classes),
                       "items": {k: v for k, v in detail.items()}}, fh, ensure_ascii=False, indent=1)
        print("снимок: " + args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
