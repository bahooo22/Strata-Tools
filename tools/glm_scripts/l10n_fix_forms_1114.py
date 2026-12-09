"""Смысловые правки форм, поставленных l10n_translate_1114.py.

Причина правок (каждая сверена словарём через l10n_probe_forms_1114.py):
  tlh chenmoHma'  -> суффикс -ma' значит «до», а не «после»; кроме того, мера
                     форму не подтверждает. Берём каталожный образец «после
                     сделанного» -pu' + 'ej.
  tlh bIy         -> в словаре такого слова нет; «другой» = latlh.
  tlh yIloS       -> loS = «быть правым»; «пользоваться» = lo'.
  qya Á-cilë      -> cilë = «выбирать», а в кнопке «Use account» нужен глагол
                     «пользоваться» = yuhta (лемма nq); императив в каталоге
                     пишется строчной á- со слиянием (á-tulya, á-fehta).

Замена требует ровно одного вхождения старого текста в файле; после правки
файл обязан читаться как JSON, а путь обязан давать ровно новое значение.
"""

import io
import json
import sys

EDITS = {
    "tlh": [
        (
            "commitMessage.push-after-committing",
            "vem chenmoHma' vemmey yIyuv",
            "vem chenmoHpu' 'ej vemmey yIyuv",
        ),
        (
            "repositoryAccount.chooseAnotherAccount",
            "mab bIy 'e' yIwIv",
            "mab latlh 'e' yIwIv",
        ),
        (
            "repositoryAccount.useAccount",
            "mab yIloS",
            "mab 'e' yIlo'",
        ),
    ],
    "qya": [
        (
            "repositoryAccount.useAccount",
            "Á-cilë i essë",
            "á-yuhta i essë",
        ),
        (
            "repositoryAccount.chooseAnotherAccount",
            "Choose another account",
            "á-cilë hyaitë essë",
        ),
    ],
}

EN_VALUES = {
    "commitMessage.push-after-committing": "Push after committing",
    "repositoryAccount.chooseAnotherAccount": "Choose another account",
    "repositoryAccount.useAccount": "Use account",
}

for tag in sys.argv[1:] or list(EDITS):
    edits = EDITS[tag]
    path = f"app/locales/{tag}.json"
    ready_insert = []
    with io.open(path, "r", encoding="utf-8-sig", newline="") as fh:
        text = fh.read()
    before = json.loads(text)
    changed = 0
    for key_path, old, new in edits:
        group, leaf = key_path.split(".")
        current = before.get(group, {}).get(leaf)
        if current != old:
            sys.exit(f"{tag}: {key_path} = {current!r}, ожидалось {old!r}")
        old_line = f'    "{leaf}": "{old}"'
        new_line = f'    "{leaf}": "{new}"'
        if text.count(old_line) != 1:
            sys.exit(f"{tag}: строка {old_line!r} встречается {text.count(old_line)} раз")
        text = text.replace(old_line, new_line)
        changed += 1
        # путь получил перевод впервые - его надо добавить в meta.ready
        if old == EN_VALUES[key_path]:
            ready_insert.append(key_path)

    after = json.loads(text)
    for key_path, _old, new in edits:
        group, leaf = key_path.split(".")
        if after[group][leaf] != new:
            sys.exit(f"{tag}: после правки {key_path} читается как {after[group][leaf]!r}")

    if ready_insert:
        lines = text.replace("\r\n", "\n").split("\n")
        start = next(i for i, l in enumerate(lines)
                     if l.strip().startswith('"ready": ['))
        end = next(i for i in range(start + 1, len(lines))
                   if lines[i].strip() in ("]", "],"))
        existing = [lines[i].strip().rstrip(",").strip('"')
                    for i in range(start + 1, end)]
        merged = sorted(set(existing) | set(ready_insert))
        body = [f'      "{p}"' for p in merged]
        lines = lines[: start + 1] + [s + "," for s in body[:-1]] + [body[-1]] + lines[end:]
        text = "\r\n".join(lines) if "\r\n" in text else "\n".join(lines)
        json.loads(text)
        print(f"{tag}: meta.ready +{len(merged) - len(existing)}")

    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    print(f"{tag}: правок {changed}")
