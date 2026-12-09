"""Запись 3.7.0 в форковый changelog и ключ заметки в семь каталогов.

Обобщение `l10n_add_fork_note_1114.py`: версия и текст берутся из `app/package.json` и
таблицы NOTES, якорь — последний ключ прежней заметки о мерже, а не жёстко вшитый
`copilotCommit`. Тест `app/test/unit/fork-changelog-test.ts` требует запись ровно для той
версии, что стоит в `app/package.json`: мерж 3.7.0 поднял её без записи, и прогон красен.

Правка текстовая: `json.dumps` разворачивает компактные строки заметок и ломает расстановку
плюрализмов. После каждой правки файл обязан читаться как JSON, ключ — читаться по пути,
запись — совпадать с версией из `app/package.json`, а `meta.ready` — остаться отсортированным
и содержать новый путь.

 PYTHONIOENCODING=utf-8 python -X utf8 l10n_add_fork_note_1122.py --check
 PYTHONIOENCODING=utf-8 python -X utf8 l10n_add_fork_note_1122.py --apply
"""

import argparse
import io
import json
import sys

KEY = "upstreamSync370"
PATH = "releaseNotes.fork." + KEY
ANCHOR = '      "upstreamSync3612": '

NOTES = {
    "en": "Upstream 3.7.0 is merged: several GitHub accounts work at the same time",
    "ru": "База обновлена до 3.7.0: несколько учётных записей GitHub работают "
          "одноновременно",
    "uk": "Базу оновлено до 3.7.0: кілька облікових записів GitHub працюють "
          "одночасно",
    "la": "Interfacies super upstream 3.7.0 reconstructa est; plures sessiones GitHub "
          "simul operantur",
    "eo": "La interfaco estas rekonstruita sur upstream 3.7.0; pluraj GitHub-kontoj "
          "funkcias samtempe",
    "tlh": "jIH Hol chen upstream 3.7.0Daq chenmoHlu'. DaH ngIq mab yIwIv laH",
    "qya": "I fanwa lambë vinya cotya upstream 3.7.0. Sí nótima essë lávima",
}

READY_TAGS = {"la", "eo", "tlh", "qya"}
TAGS = ["en", "ru", "uk", "la", "eo", "tlh", "qya"]


def esc(value):
    return json.dumps(value, ensure_ascii=False)[1:-1]


def read(path):
    with io.open(path, "r", encoding="utf-8-sig", newline="") as fh:
        text = fh.read()
    return text, ("\r\n" if "\r\n" in text else "\n")


def write(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def add_catalog_note(tag, apply):
    path = f"app/locales/{tag}.json"
    text, eol = read(path)
    before = json.loads(text)
    if KEY in before["releaseNotes"]["fork"]:
        sys.exit(f"{tag}: ключ {KEY} уже есть")

    lines = text.split(eol)
    anchor = [i for i, line in enumerate(lines) if line.startswith(ANCHOR)]
    if len(anchor) != 1:
        sys.exit(f"{tag}: якорь найден {len(anchor)} раз, ожидался один")
    i = anchor[0]
    if not lines[i].rstrip().endswith(","):
        lines[i] = lines[i].rstrip() + ","
    lines.insert(i + 1, f'      "{KEY}": "{esc(NOTES[tag])}"')

    added = 0
    if tag in READY_TAGS:
        start = next(j for j, line in enumerate(lines)
                     if line.strip().startswith('"ready": ['))
        end = next(j for j in range(start + 1, len(lines))
                   if lines[j].strip() in ("]", "],"))
        existing = [lines[j].strip().rstrip(",").strip('"')
                    for j in range(start + 1, end)]
        if existing != sorted(existing):
            sys.exit(f"{tag}: meta.ready был не отсортирован — правка остановлена")
        if PATH in existing:
            sys.exit(f"{tag}: {PATH} уже в meta.ready")
        merged = sorted(set(existing) | {PATH})
        body = [f'      "{p}"' for p in merged]
        lines = (lines[: start + 1] + [s + "," for s in body[:-1]] + [body[-1]]
                 + lines[end:])
        added = len(merged) - len(existing)

    new_text = eol.join(lines)
    after = json.loads(new_text)
    if after["releaseNotes"]["fork"][KEY] != NOTES[tag]:
        sys.exit(f"{tag}: ключ читается иначе, чем задано")
    lost = set(before["releaseNotes"]["fork"]) - set(after["releaseNotes"]["fork"])
    if lost:
        sys.exit(f"{tag}: пропали прежние ключи {sorted(lost)}")
    print(f"{tag}: заметка вставлена, meta.ready +{added}")
    if apply:
        write(path, new_text)


def add_release_entry(version, date, apply):
    path = "changelog-fork.json"
    text, eol = read(path)
    before = json.loads(text)
    if any(r["version"] == version for r in before["releases"]):
        sys.exit(f"запись для {version} уже есть")
    lines = text.split(eol)
    anchor = [i for i, line in enumerate(lines) if line.strip() == '"releases": [']
    if len(anchor) != 1:
        sys.exit('"releases": [ не найден ровно один раз')
    i = anchor[0]
    block = [
        "    {",
        f'      "version": "{version}",',
        f'      "pub_date": "{date}",',
        '      "notes": [',
        f'        {{ "kind": "improved", "key": "{PATH}" }}',
        "      ]",
        "    },",
    ]
    new_text = eol.join(lines[: i + 1] + block + lines[i + 1:])
    after = json.loads(new_text)
    if after["releases"][0]["version"] != version:
        sys.exit("запись не встала первой")
    if [r["version"] for r in after["releases"][1:]] != [r["version"] for r in before["releases"]]:
        sys.exit("прежние записи изменились по составу или порядку")
    print(f"changelog-fork.json: записей {len(before['releases'])} -> "
          f"{len(after['releases'])}, первая {version}")
    if apply:
        write(path, new_text)


def main():
    ap = argparse.ArgumentParser()
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    apply = a.apply

    version = json.loads(read("app/package.json")[0])["version"]
    print("версия из app/package.json:", version, "ключ:", PATH)
    for tag in TAGS:
        add_catalog_note(tag, apply)
    add_release_entry(version, "2026-11-22T00:00:00Z", apply)
    print("применено" if apply else "только проверка")


if __name__ == "__main__":
    main()
