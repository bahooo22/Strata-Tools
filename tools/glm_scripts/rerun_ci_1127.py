"""Перезапуск джобов GitHub Actions по id запуска (носитель 27.11).

Два режима: по умолчанию только читает состояние запуска и печатает, что будет сделано;
`--go` отправляет POST. Это нужно, потому что GitHub MCP в этом дереве не работает ни на чтение,
ни на запись, а токен живёт только в credential helper.

Эндпоинты (замер 27.11):
  POST /actions/runs/{id}/rerun-failed-jobs  - перезапускает только красные джобы
  POST /actions/runs/{id}/rerun              - перезапускает весь запуск (с failed_only=false)
Оба отдают 201 и НЕ принимают тело с merge-параметрами.

Использование:
  python -X utf8 rerun_ci_1127.py --run 45989056773          # только показать
  python -X utf8 rerun_ci_1127.py --run 45989056773 --go     # перезапустить красные джобы
"""

import argparse
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

REPO = 'bahooo22/github_desktop'
API = 'https://api.github.com'


def token():
    out = subprocess.run(
        ['git', 'credential', 'fill'],
        input='protocol=https\nhost=github.com\n\n',
        capture_output=True,
        text=True,
    ).stdout
    for line in out.splitlines():
        # Токен не печатается ни при каком коде ответа.
        if line.startswith('password='):
            return line.split('=', 1)[1].strip()
    raise SystemExit('токен не найден в credential helper')


def api(method, path, tok):
    req = urllib.request.Request(
        API + path,
        method=method,
        headers={
            'Authorization': 'Bearer ' + tok,
            'Accept': 'application/vnd.github+json',
            'User-Agent': 'BaHooo-fork',
            'X-GitHub-Api-Version': '2022-11-28',
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.status, json.loads(resp.read().decode() or '{}')
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode() or '{}')


def report(run, tok, label):
    status, data = api('GET', f'/repos/{REPO}/actions/runs/{run}', tok)
    if status != 200:
        print(f'{label}: GET run -> {status} {json.dumps(data, ensure_ascii=False)[:200]}')
        return None
    print(
        f'{label}: run={run} [{data["name"]}] status={data["status"]} '
        f'conclusion={data.get("conclusion")} attempt={data.get("run_attempt")} '
        f'head={data["head_sha"][:10]} event={data["event"]}'
    )
    _, jobs = api('GET', f'/repos/{REPO}/actions/runs/{run}/jobs?per_page=100', tok)
    for job in jobs.get('jobs', []):
        print(f'    {job["name"]}: {job["status"]} {job.get("conclusion")}')
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True, type=int)
    ap.add_argument('--go', action='store_true', help='отправить POST, иначе только показ')
    ap.add_argument('--all', action='store_true',
                    help='перезапустить весь запуск, а не только красные джобы')
    ap.add_argument('--watch', action='store_true',
                    help='опрашивать запуск до его окончания, печатая джобы раз в интервал')
    ap.add_argument('--interval', type=int, default=120)
    ap.add_argument('--limit', type=int, default=25)
    args = ap.parse_args()

    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

    tok = token()
    if args.watch:
        for i in range(args.limit):
            data = report(args.run, tok, f'итерация {i + 1}')
            if data and data['status'] == 'completed':
                print(f"DONE attempt={data.get('run_attempt')} conclusion={data.get('conclusion')}")
                return
            time.sleep(args.interval)
        print('LIMIT: запуск не завершился в отведённое время')
        return

    report(args.run, tok, 'до')
    if not args.go:
        print('режим без --go: POST не отправлялся')
        return
    path = (f'/repos/{REPO}/actions/runs/{args.run}/rerun' if args.all
            else f'/repos/{REPO}/actions/runs/{args.run}/rerun-failed-jobs')
    status, data = api('POST', path, tok)
    print(f'POST {path} -> http={status}')
    if status not in (201, 200, 202):
        print(json.dumps(data, ensure_ascii=False)[:600])


if __name__ == '__main__':
    main()
