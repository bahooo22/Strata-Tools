# Носитель тела PR для ветки форка: RU- или EN-шапка + тело файла, мерки площади и
# список коммитов берутся из git, а не из памяти.
#
# Использование:
#   python -X utf8 pr_body_carrier_1127.py --base origin/development [--head HEAD]
#       [--title-file ФАЙЛ] [--body-file ФАЙЛ] [--out ФАЙЛ] [--create]
#
# --create НЕ трогает GitHub: он только печатает, каким вызовом MCP открыть PR, потому
# что отправка правки в чужой репозиторий остаётся решением пользователя.

import argparse
import json
import subprocess
import sys


def git(*args):
    proc = subprocess.run(['git'] + list(args), capture_output=True, text=True,
                          encoding='utf-8', errors='replace')
    if proc.returncode != 0:
        raise SystemExit(f'git {" ".join(args)}: rc={proc.returncode} {proc.stderr.strip()[:200]}')
    return proc.stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default='origin/development')
    ap.add_argument('--head', default='HEAD')
    ap.add_argument('--title-file')
    ap.add_argument('--body-file', required=True)
    ap.add_argument('--out')
    ap.add_argument('--create', action='store_true')
    args = ap.parse_args()

    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

    merge_base = git('merge-base', args.base, args.head).strip()
    counts = git('rev-list', '--count', f'{merge_base}..{args.head}').strip()
    merges = git('rev-list', '--count', '--merges', f'{merge_base}..{args.head}').strip()
    numstat = git('diff', '--numstat', merge_base, args.head)
    files = adds = dels = 0
    for line in numstat.splitlines():
        parts = line.split('\t')
        if len(parts) >= 3:
            files += 1
            adds += int(parts[0]) if parts[0].isdigit() else 0
            dels += int(parts[1]) if parts[1].isdigit() else 0
    log = git('log', '--format=%h %s', f'{args.base}..{args.head}').strip().splitlines()

    print(f'merge-base={merge_base[:10]} коммитов={counts} мержей={merges}')
    print(f'площадь: файлов={files} +{adds} -{dels}')
    print(f'коммитов в диапазоне: {len(log)}')
    for line in log[:12]:
        print(f'  {line}')

    body = open(args.body_file, encoding='utf-8').read()
    title = ''
    if args.title_file:
        title = open(args.title_file, encoding='utf-8').read().strip()
    full = (f'{title}\n\n{body}' if title else body).rstrip() + '\n'
    if args.out:
        with open(args.out, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(full)
        print(f'записано: {args.out} ({len(full.encode("utf-8"))} байт)')
    if args.create:
        print('ВЫЗОВ (отправка остаётся за пользователем):')
        print(json.dumps({
            'tool': 'mcp__GitHub__create_pull_request',
            'args': {'owner': 'bahooo22', 'repo': 'github_desktop', 'base': 'development',
                     'head': 'upstream-sync-1127', 'title': title, 'body': '<см. --out>'},
        }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
