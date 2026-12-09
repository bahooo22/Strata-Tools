"""Добавляет новые ключи локализации в каталоги форка.

Правка текстовая: json.dumps по этим файлам не годится, он ломает компактные
массивы. Новый ключ в группе вставляется перед закрывающей скобкой группы, новая
группа — перед последней скобкой файла, путь в meta.ready — по сортировке.

После каждой правки: json.loads обязан пройти, а добавленные пути должны
читаться именно теми значениями, что заданы в таблице.
"""

import io
import json
import sys

EN = {
    "commitMessage": {
        "manual-description": "Write the commit summary and description yourself.",
        "copilot-mode": "Commit with Copilot",
        "copilot-mode-description": "Copilot splits the selected changes into commits and writes their messages.",
        "push-after-committing": "Push after committing",
    },
    "repositoryAccount": {
        "title": "Repository account",
        "assignedTo": "{name} is assigned to @{login} on {endpoint}. Sign in to continue using this account.",
        "chooseAnotherAccount": "Choose another account",
        "chooseAccount": "Choose the account to use for GitHub API requests and HTTPS authentication for {name} on {endpoint}. This does not change your Git author name or email.",
        "signIn": "Sign in",
        "useAccount": "Use account",
    },
}


def esc(value):
    return json.dumps(value, ensure_ascii=False)[1:-1]


def group_bounds(lines, group):
    start = next(i for i, l in enumerate(lines) if l == f'  "{group}": {{')
    end = next(i for i in range(start + 1, len(lines)) if lines[i] in ("  }", "  },"))
    return start, end


def add_to_group(lines, group, entries):
    start, end = group_bounds(lines, group)
    items = [f'    "{k}": "{esc(v)}"' for k, v in entries.items()]
    body = [s + "," for s in items[:-1]] + [items[-1]]
    # запятая последней существующей записи группы
    if not lines[end - 1].rstrip().endswith(","):
        lines[end - 1] = lines[end - 1].rstrip() + ","
    return lines[:end] + body + lines[end:]


def add_new_group(lines, group, entries):
    last = len(lines) - 1
    while lines[last].strip() == "":
        last -= 1
    assert lines[last] == "}", lines[last]
    closer = last - 1
    assert lines[closer] in ("  }", "  },"), lines[closer]
    if lines[closer] == "  }":
        lines[closer] = "  },"
    block = [f'  "{group}": {{']
    items = [f'    "{k}": "{esc(v)}"' for k, v in entries.items()]
    block += [s + "," for s in items[:-1]] + [items[-1]]
    block.append("  }")
    # новая группа идёт ПОСЛЕ закрытия предыдущей, но до финальной скобки файла
    return lines[: last] + block + lines[last:]


def add_ready(lines, paths):
    start = next(i for i, l in enumerate(lines) if l.strip().startswith('"ready": ['))
    end = next(i for i in range(start + 1, len(lines)) if lines[i].strip() in ("]", "],"))
    existing = [
        lines[i].strip().rstrip(",").strip('"') for i in range(start + 1, end)
    ]
    merged = sorted(set(existing) | set(paths))
    if len(merged) == len(existing):
        return lines, 0
    body = [f'      "{p}"' for p in merged]
    return lines[: start + 1] + [s + "," for s in body[:-1]] + [body[-1]] + lines[end :], len(merged) - len(existing)


def apply(tag, table, with_ready):
    path = f"app/locales/{tag}.json"
    with io.open(path, "r", encoding="utf-8-sig", newline="") as fh:
        text = fh.read()
    before = json.loads(text)
    crlf = "\r\n" in text
    lines = text.split("\r\n" if crlf else "\n")

    ready_paths = []
    for group, entries in table.items():
        if group in before:
            lines = add_to_group(lines, group, entries)
        else:
            lines = add_new_group(lines, group, entries)
        ready_paths += [f"{group}.{k}" for k in entries]

    added_ready = 0
    if with_ready:
        lines, added_ready = add_ready(lines, ready_paths)

    new_text = ("\r\n" if crlf else "\n").join(lines)
    after = json.loads(new_text)
    for group, entries in table.items():
        for k, v in entries.items():
            got = after.get(group, {}).get(k)
            if got != v:
                sys.exit(f"{tag}: {group}.{k} читается как {got!r}, ожидалось {v!r}")
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(new_text)
    print(
        f"{tag}: ключей добавлено {sum(len(e) for e in table.values())}, "
        f"строк {len(text.splitlines())} -> {len(lines)}, meta.ready +{added_ready}"
    )


if __name__ == "__main__":
    tags = [a for a in sys.argv[1:] if not a.startswith("--")]
    with_ready = "--ready" in sys.argv
    for tag in tags:
        apply(tag, EN, with_ready)
