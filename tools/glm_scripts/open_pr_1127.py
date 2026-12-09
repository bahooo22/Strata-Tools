# Открытие PR в форке через GitHub REST без перепечатки тела в аргумент.
# Токен берётся из credential helper внутри процесса и не печатается.
#
# Использование:
#   python -X utf8 open_pr_1127.py --repo bahooo22/github_desktop \
#       --base development --head upstream-sync-1127 \
#       --title-file ФАЙЛ --body-file ФАЙЛ [--check]

import argparse
import json
import subprocess
import sys
import urllib.error
import urllib.request


def token_for(host='github.com'):
    proc = subprocess.run(['git', 'credential', 'fill'], input=f'protocol=https\nhost={host}\n\n',
                          capture_output=True, text=True)
    for line in proc.stdout.splitlines():
        if line.startswith('password='):
            return line[len('password='):].strip()
    raise SystemExit('credential helper не вернул token')


def api(method, url, token, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        'Authorization': f'Bearer {token}',
        'Accept': 'application/vnd.github+json',
        'User-Agent': 'fork-pr-carrier',
        'X-GitHub-Api-Version': '2022-11-28',
    })
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode() or '{}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repo', default='bahooo22/github_desktop')
    ap.add_argument('--base', default='development')
    ap.add_argument('--head', default='upstream-sync-1127')
    ap.add_argument('--title-file', required=True)
    ap.add_argument('--body-file', required=True)
    ap.add_argument('--check', action='store_true',
                    help='только показать, будет ли создан PR, без POST')
    args = ap.parse_args()

    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

    title = open(args.title_file, encoding='utf-8').read().strip()
    body = open(args.body_file, encoding='utf-8').read()
    print(f'title={title!r} title_len={len(title)} body_bytes={len(body.encode())}')
    if args.check:
        print('режим --check: POST не отправлялся')
        return

    token = token_for()
    status, payload = api('POST', f'https://api.github.com/repos/{args.repo}/pulls', token, {
        'title': title, 'head': args.head, 'base': args.base, 'body': body,
    })
    print(f'http={status}')
    if status in (201, 200):
        print(f'PR #{payload["number"]} {payload["html_url"]} state={payload["state"]} '
              f'commits={payload["commits"]} files={payload["changed_files"]} '
              f'+{payload["additions"]}/-{payload["deletions"]} sha={payload["head"]["sha"][:10]}')
    else:
        print(json.dumps(payload, ensure_ascii=False)[:800])


if __name__ == '__main__':
    main()
