"""Запись текущей версии в форковый changelog и ключ заметки в семь каталогов.

Наследник l10n_add_fork_note_1114.py, но с параметрами: версия берётся из
app/package.json, ключ, дата и тексты - из JSON-файла заметок, якорь вставки -
последняя запись группы releaseNotes.fork, а не хардкодное имя.

Тест app/test/unit/fork-changelog-test.ts требует запись ровно для той версии,
которая стоит в app/package.json. Правка текстовая: json.dumps разворачивает
компактные строки changelog-fork.json и ломает расстановку плюрализмов в
каталогах.

Режимы: --check печатает, что встанет, и ничего не пишет; --apply пишет.
"""

import argparse
import io
import json
import sys


def read(path):
    with io.open(path, "r", encoding="utf-8-sig", newline="") as fh:
        text = fh.read()
    return text, ("\r\n" if "\r\n" in text else "\n")


def write(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def esc(value):
    return json.dumps(value, ensure_ascii=False)[1:-1]


def last_fork_key(lines):
    """Индекс последней строки-значения в группе releaseNotes.fork."""
    start = next(i for i, l in enumerate(lines) if l.strip() == '"fork": {')
    last = None
    for i in range(start + 1, len(lines)):
        stripped = lines[i].strip()
        if stripped in ("}", "},"):
            break
        if stripped.startswith('"') and '": "' in stripped:
            last = i
    if last is None:
        sys.exit("в группе releaseNotes.fork нет ни одной строки-значения")
    return last


def add_catalog_note(tag, leaf, path, note, mark_ready, apply):
    file_path = f"app/locales/{tag}.json"
    text, eol = read(file_path)
    before = json.loads(text)
    group = before["releaseNotes"]["fork"]
    if leaf in group:
        sys.exit(f"{tag}: ключ {leaf} уже есть")

    lines = text.split(eol)
    i = last_fork_key(lines)
    anchor_count = sum(1 for l in lines if f'"{leaf}":' in l)
    if anchor_count:
        sys.exit(f"{tag}: ключ уже встречается в файле {anchor_count} раз")
    indent = lines[i][: len(lines[i]) - len(lines[i].lstrip())]
    tail = lines[i].rstrip()
    if tail.endswith(","):
        new_line = indent + f'"{leaf}": "{esc(note)}",'
    else:
        lines[i] = tail + ","
        new_line = indent + f'"{leaf}": "{esc(note)}"'

    added = 0
    body = lines[: i + 1] + [new_line] + lines[i + 1 :]
    if mark_ready:
        start = next(j for j, l in enumerate(body) if l.strip().startswith('"ready": ['))
        end = next(j for j in range(start + 1, len(body)) if body[j].strip() in ("]", "],"))
        existing = [body[j].strip().rstrip(",").strip('"') for j in range(start + 1, end)]
        merged = sorted(set(existing) | {path})
        added = len(merged) - len(existing)
        entries = [f'      "{p}"' for p in merged]
        body = body[: start + 1] + [s + "," for s in entries[:-1]] + [entries[-1]] + body[end:]

    after = json.loads(eol.join(body))
    if after["releaseNotes"]["fork"][leaf] != note:
        sys.exit(f"{tag}: ключ читается иначе, чем задано")
    stripped = json.loads(eol.join(body))
    del stripped["releaseNotes"]["fork"][leaf]
    ready_after = set(stripped["meta"].pop("ready", []))
    ready_before = set(before["meta"].pop("ready", []))
    if ready_after - ready_before != ({path} if mark_ready else set()):
        sys.exit(f"{tag}: meta.ready изменился непредельно: {sorted(ready_after - ready_before)}")
    if ready_before - ready_after:
        sys.exit(f"{tag}: из meta.ready что-то пропало: {sorted(ready_before - ready_after)}")
    if stripped != before:
        sys.exit(f"{tag}: кроме нового ключа изменилось что-то ещё")
    if apply:
        write(file_path, eol.join(body))
    print(f"{tag}: {'добавлено' if apply else 'встанет'} {path}, meta.ready +{added}")


def add_release_entry(version, date, path, apply):
    file_path = "changelog-fork.json"
    text, eol = read(file_path)
    before = json.loads(text)
    if any(r["version"] == version for r in before["releases"]):
        sys.exit(f"запись для {version} уже есть")
    lines = text.split(eol)
    anchor = [i for i, l in enumerate(lines) if l.strip() == '"releases": [']
    if len(anchor) != 1:
        sys.exit('"releases": [ не найден ровно один раз')
    i = anchor[0]
    block = [
        "    {",
        f'      "version": "{version}",',
        f'      "pub_date": "{date}",',
        '      "notes": [',
        f'        {{ "kind": "improved", "key": "{path}" }}',
        "      ]",
        "    },",
    ]
    body = lines[: i + 1] + block + lines[i + 1 :]
    after = json.loads(eol.join(body))
    if after["releases"][0]["version"] != version:
        sys.exit("запись не встала первой")
    if apply:
        write(file_path, eol.join(body))
    print(
        f"changelog-fork.json: записей {len(before['releases'])} -> "
        f"{len(after['releases'])}, первая {after['releases'][0]['version']}"
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--notes", required=True, help="JSON: ключ, дата, тексты по тегам")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    spec = json.load(io.open(args.notes, encoding="utf-8"))
    leaf = spec["key"]
    path = "releaseNotes.fork." + leaf
    version = json.loads(read("app/package.json")[0])["version"]
    tags = ("en", "ru", "uk", "la", "eo", "tlh", "qya")
    missing = [t for t in tags if t not in spec["notes"]]
    if missing:
        sys.exit(f"нет текстов для {missing}")
    ready_tags = {"la", "eo", "tlh", "qya"}
    print(f"версия из app/package.json: {version}, ключ: {path}")
    for tag in tags:
        add_catalog_note(tag, leaf, path, spec["notes"][tag], tag in ready_tags, args.apply)
    add_release_entry(version, spec["pub_date"], path, args.apply)
    print("APPLIED" if args.apply else "CHECK OK (не записано)")


if __name__ == "__main__":
    main()
