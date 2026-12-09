"""Инвентаризация хеш-ссылок в документации: достижимость из main, а не существование объекта.

Зачем: после переписывания истории объект старого коммита продолжает существовать (его держат
страховочные теги и ветки), поэтому проверка «резолвится ли» даёт ложное «стабилен». Ссылка в
документации полезна только если коммит достижим из main — иначе на GitHub она не откроется.

Использование: python audit_hash_refs.py КОРЕНЬ_РЕПО ФАЙЛ...
"""
import re
import subprocess
import sys

TOKEN = re.compile(r'(?<![0-9a-zA-Z])([0-9a-f]{7,10})(?![0-9a-zA-Z])')


def run(repo, *args):
    return subprocess.run(('git', '-C', repo) + args, capture_output=True, text=True)


def classify(repo, token):
    resolved = run(repo, 'rev-parse', '--verify', '-q', token + '^{commit}')
    if resolved.returncode != 0 or not resolved.stdout.strip():
        return 'не коммит', None
    full = resolved.stdout.strip()
    ancestor = run(repo, 'merge-base', '--is-ancestor', full, 'main')
    if ancestor.returncode == 0:
        return 'в main', full
    subject = run(repo, 'log', '-1', '--format=%s', full).stdout.strip()
    return 'ВНЕ main', full + ' | ' + subject[:60]


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    repo = sys.argv[1]
    counts = {}
    rows = []
    for path in sys.argv[2:]:
        with open(path, 'r', encoding='utf-8') as fh:
            for lineno, line in enumerate(fh, 1):
                for m in TOKEN.finditer(line):
                    token = m.group(1)
                    verdict, detail = classify(repo, token)
                    counts[verdict] = counts.get(verdict, 0) + 1
                    if verdict == 'ВНЕ main':
                        rows.append(f'{path}:{lineno}  {token}  {detail}')
    for verdict, count in sorted(counts.items()):
        print(f'{verdict}: {count}')
    print()
    if rows:
        print('требуют перенаправления или явной пометки как исторические:')
        for row in rows:
            print('  ' + row)
    else:
        print('ссылок вне main нет')
    return 0


if __name__ == '__main__':
    sys.exit(main())
