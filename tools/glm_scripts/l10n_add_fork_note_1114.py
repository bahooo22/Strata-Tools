"""Запись 3.6.12-beta1 в форковый changelog и ключ заметки в семь каталогов.

Тест app/test/unit/fork-changelog-test.ts требует запись ровно для той версии,
которая стоит в app/package.json; без неё прогон красен. Записи держатся в
отдельном changelog-fork.json (см. app/src/lib/fork-changelog.ts), а текст
заметки - ключом к каталогу, чтобы панель «Примечания к выпуску» оставалась
локализованной.

Правка текстовая: json.dumps разворачивает компактные строки заметок и ломает
расстановку плюралов в каталогах. После правки файл обязан читаться как JSON,
ключ обязан читаться по пути, а запись - совпадать с версией из package.json.
"""

import io
import json
import sys

KEY = "upstreamSync3612"
PATH = "releaseNotes.fork." + KEY

NOTES = {
    "en": "Upstream 3.6.11 and 3.6.12-beta1 are merged: a manual commit can push "
          "itself afterwards, and each repository can be given its own account",
    "ru": "База обновлена до 3.6.11 и 3.6.12-beta1: ручной коммит умеет сам "
          "отправляться следом, и каждому репозиторию можно назначить свою "
          "учётную запись",
    "uk": "Базу оновлено до 3.6.11 і 3.6.12-beta1: ручний коміт вміє сам "
          "надсилатися слідом, і кожному репозиторію можна призначити власний "
          "обліковий запис",
    "la": "Interfacies super upstream 3.6.11 et 3.6.12-beta1 reconstructa est; "
          "commitus manualis per se ipsum pelli potest, et unicuique repositorio "
          "sua sessio attribui potest",
    "eo": "La interfaco estas rekonstruita sur upstream 3.6.11 kaj 3.6.12-beta1; "
          "mana komito povas sin mem puŝi poste, kaj ĉiu deponejo povas ricevi "
          "sian propran konton",
    "tlh": "jIH Hol chen upstream 3.6.11 'ej 3.6.12-beta1 yorDaq chenmoHlu'. DaH "
           "De' ngaSwI' mab yIwIv laH, 'ej vem chenmoHpu' vemmey yIyuv laH.",
    "qya": "I fanwa lambë vinya carienë pá i upstream 3.6.11 ar 3.6.12-beta1 "
           "cotya. Sí haura essë cilienë, ar i minatacë nirien.",
}

READY_TAGS = {"la", "eo", "tlh", "qya"}


def esc(value):
    return json.dumps(value, ensure_ascii=False)[1:-1]


def read(path):
    with io.open(path, "r", encoding="utf-8-sig", newline="") as fh:
        text = fh.read()
    return text, ("\r\n" if "\r\n" in text else "\n")


def write(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def add_catalog_note(tag):
    path = f"app/locales/{tag}.json"
    text, eol = read(path)
    before = json.loads(text)
    group, leaf = "fork", KEY
    if leaf in before["releaseNotes"][group]:
        sys.exit(f"{tag}: ключ {leaf} уже есть")

    lines = text.split(eol)
    anchor = [i for i, l in enumerate(lines) if l.startswith('      "copilotCommit"')]
    if len(anchor) != 1:
        sys.exit(f"{tag}: якорь copilotCommit найден {len(anchor)} раз")
    i = anchor[0]
    if not lines[i].rstrip().endswith(","):
        lines[i] = lines[i].rstrip() + ","
    lines.insert(i + 1, f'      "{leaf}": "{esc(NOTES[tag])}"')

    if tag in READY_TAGS:
        start = next(j for j, l in enumerate(lines)
                     if l.strip().startswith('"ready": ['))
        end = next(j for j in range(start + 1, len(lines))
                   if lines[j].strip() in ("]", "],"))
        existing = [lines[j].strip().rstrip(",").strip('"')
                    for j in range(start + 1, end)]
        merged = sorted(set(existing) | {PATH})
        body = [f'      "{p}"' for p in merged]
        lines = lines[: start + 1] + [s + "," for s in body[:-1]] + [body[-1]] + lines[end:]
        added = len(merged) - len(existing)
    else:
        added = 0

    text = eol.join(lines)
    after = json.loads(text)
    if after["releaseNotes"][group][leaf] != NOTES[tag]:
        sys.exit(f"{tag}: ключ читается иначе, чем задано")
    write(path, text)
    print(f"{tag}: заметка добавлена, meta.ready +{added}")


def add_release_entry(version, date):
    path = "changelog-fork.json"
    text, eol = read(path)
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
        f'        {{ "kind": "improved", "key": "{PATH}" }}',
        "      ]",
        "    },",
    ]
    lines = lines[: i + 1] + block + lines[i + 1:]
    text = eol.join(lines)
    after = json.loads(text)
    if after["releases"][0]["version"] != version:
        sys.exit("запись не встала первой")
    write(path, text)
    print(f"changelog-fork.json: записей {len(before['releases'])} -> {len(after['releases'])}")


if __name__ == "__main__":
    version = json.loads(read("app/package.json")[0])["version"]
    for tag in ("en", "ru", "uk", "la", "eo", "tlh", "qya"):
        add_catalog_note(tag)
    add_release_entry(version, "2026-11-14T00:00:00Z")
    if sys.argv[1:]:
        sys.exit("аргументы не нужны")
