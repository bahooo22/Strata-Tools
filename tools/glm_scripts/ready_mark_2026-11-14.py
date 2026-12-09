"""Проход готовности: дописать переведённые пути волны в meta.ready.

Пути вставляются в текстовом блоке "ready": [...] в сортированном порядке,
байты остального файла (CRLF, BOM, отступы) не трогаются.
Перед вставкой каждый путь проверяется на фактический перевод: значение
должно отличаться от en (для @darwin/@other — каждая вариация).

 PYTHONIOENCODING=utf-8 python ready_mark_2026-11-14.py --keys E:/tmp/wave1_qya.json \
     --catalogs app/locales/la.json,app/locales/eo.json --apply
"""

import argparse
import io
import json
import sys

BOM = b"\xef\xbb\xbf"


def resolve(node, path):
    cur = node
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def translated(value, en_value):
    if isinstance(value, dict):
        if isinstance(en_value, dict):
            return all(
                k in value and value[k] != en_value.get(k) for k in ("@darwin", "@other")
            )
        return False
    if not isinstance(value, str):
        return False
    if isinstance(en_value, dict):
        return value not in en_value.values()
    return value != en_value


def ready_indent(raw):
    """Отступ элементов блока ready по первой строке блока."""
    text = raw.decode("utf-8-sig")
    nl = "\r\n" if "\r\n" in text else "\n"
    start = text.index('"ready": [') + len('"ready": [')
    first = text.index(nl, start) + len(nl)
    line = text[first : text.index(nl, first)]
    return len(line) - len(line.lstrip())


def insert_paths(raw, paths, indent):
    """Вставляет пути в отсортированный блок "ready": [...]."""
    text = raw.decode("utf-8")
    nl = "\r\n" if "\r\n" in text else "\n"
    start = text.index('"ready": [')
    open_at = start + len('"ready": [')
    close_at = None
    pos = open_at
    while True:
        nl_at = text.index(nl, pos)
        line_end = text.index(nl, nl_at + len(nl))
        if text[nl_at + len(nl) : line_end].strip() == "]":
            close_at = nl_at
            break
        pos = nl_at + len(nl)
    block = text[open_at:close_at]
    items = [ln.strip().rstrip(",") for ln in block.split(nl) if ln.strip()]
    if items != sorted(items):
        raise SystemExit("блок ready не отсортирован — правку делать нельзя")
    todo = []
    for p in paths:
        q = json.dumps(p, ensure_ascii=False)
        if q not in items:
            todo.append(q)
    if not todo:
        return raw, 0
    merged = sorted(items + todo)
    new_block = "".join(
        nl + " " * indent + item + ("," if i < len(merged) - 1 else "")
        for i, item in enumerate(merged)
    )
    out = text[:open_at] + new_block + text[close_at:]
    return out.encode("utf-8"), len(todo)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keys", required=True)
    ap.add_argument("--catalogs", required=True)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()

    keys = list(json.load(io.open(a.keys, encoding="utf-8-sig")))
    en = json.load(io.open("app/locales/en.json", encoding="utf-8-sig"))
    failures = 0

    for path in a.catalogs.split(","):
        raw = io.open(path, "rb").read()
        bom = raw[:3] == b"\xef\xbb\xbf"
        d = json.loads(raw.decode("utf-8-sig"))
        ready = d.get("meta", {}).get("ready")
        if ready is None:
            print(f"{path}: meta.ready нет — пропускаю")
            failures += 1
            continue
        indent = ready_indent(raw)
        todo, skipped = [], []
        for k in keys:
            if k in set(ready):
                continue
            if translated(resolve(d, k), resolve(en, k)):
                todo.append(k)
            else:
                skipped.append(k)
        print(f"{path}: готово к отметке {len(todo)}, не переведено {len(skipped)}")
        for k in skipped:
            print("   !", k, "—", json.dumps(resolve(d, k), ensure_ascii=False)[:80])
        if todo and a.apply:
            out, n = insert_paths(raw, todo, indent)
            io.open(path, "wb").write(out)
            print(f"   вставлено {n} путей, BOM на месте={out.startswith(BOM) == bom}")
        elif todo:
            print("   (--apply не задан, файл не изменён)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
