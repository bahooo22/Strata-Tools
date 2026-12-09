"""Читает логи job GitHub Actions без токена Actions.

Ловушка, из-за которой первая попытка дала 401: /actions/jobs/{id}/logs отвечает 302 на подписанный
Azure-blob, а urllib передаёт заголовок Authorization за редиректом — Azure на него отвечает
`InvalidAuthenticationInfo`. Поэтому редирект не FOLLOW-ся: берётся Location, а второй запрос идёт
без Authorization вовсе (ссылка уже подписана).

Использование:
  python -X utf8 job_logs_1127.py <job_id> [<job_id> ...]        # скачать в E:/tmp/cilog_<id>.txt
  python -X utf8 job_logs_1127.py --runs <run_id>                 # список job'ов run'а с шагами
Токен берётся из credential helper внутри скрипта и не печатается; он нужен только для первого
запроса, который выдаёт Location.
"""

import json
import subprocess
import sys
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
        if line.startswith('password='):
            return line.split('=', 1)[1].strip()
    raise SystemExit('токен не найден в credential helper')


def api(url, tok):
    req = urllib.request.Request(
        url,
        headers={
            'Authorization': 'Bearer ' + tok,
            'Accept': 'application/vnd.github+json',
            'User-Agent': 'BaHooo-fork',
            'X-GitHub-Api-Version': '2022-11-28',
        },
    )
    return json.load(urllib.request.urlopen(req, timeout=120))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def log_location(job, tok):
    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(
        f'{API}/repos/{REPO}/actions/jobs/{job}/logs',
        headers={
            'Authorization': 'Bearer ' + tok,
            'Accept': 'application/vnd.github+json',
            'User-Agent': 'BaHooo-fork',
        },
    )
    # urllib с redirect_request -> None НЕ возвращает ответ 302, а бросает HTTPError,
    # поэтому заголовок Location читается из исключения.
    try:
        resp = opener.open(req, timeout=120)
        status, headers = resp.status, resp.headers
    except urllib.error.HTTPError as err:
        status, headers = err.code, err.headers
    if status not in (301, 302, 303, 307, 308):
        raise SystemExit(f'job {job}: не редирект, а {status}')
    location = headers.get('Location')
    if not location:
        raise SystemExit(f'job {job}: {status} без Location — лог ещё не собран')
    return location


def fetch_raw(url):
    # Второй вход — без Authorization: подписанная ссылка Azure сама даёт право доступа.
    req = urllib.request.Request(url, headers={'User-Agent': 'BaHooo-fork'})
    try:
        return urllib.request.urlopen(req, timeout=300).read()
    except urllib.error.HTTPError as err:
        # Незавершённая джоба: Location отдаётся, а blob появляется только после финала шага.
        raise SystemExit(f'Azure ответил {err.code} — лога ещё нет (джоба не завершена)')


def dump(job):
    tok = token()
    data = fetch_raw(log_location(job, tok))
    path = f'E:/tmp/cilog_{job}.txt'
    with open(path, 'wb') as handle:
        handle.write(data)
    print(f'job {job}: {len(data)} байт -> {path}')
    lines = data.decode('utf-8', 'replace').splitlines()
    hits = [
        line
        for line in lines
        if '##[error]' in line or 'Error [TestingLibraryElementError]' in line
    ]
    print(f'  строк {len(lines)}, ##[error] {len(hits)}')
    for line in hits[:15]:
        print('  ', line[26:][:220])


def jobs_of_run(run, tok):
    data = api(f'{API}/repos/{REPO}/actions/runs/{run}/jobs', tok)
    for job in data['jobs']:
        print(f"job {job['id']} {job['name']} {job['status']} {job['conclusion']}")
        for step in job.get('steps', []):
            if step.get('conclusion') == 'failure':
                print(f"    FAILURE STEP {step['name']}")
        failing = [j['id'] for j in [job] if job['conclusion'] == 'failure']
        for job_id in failing:
            dump(job_id)


def main():
    args = sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)
    if args[0] == '--runs':
        jobs_of_run(args[1], token())
        return
    for job in args:
        dump(job)


if __name__ == '__main__':
    main()
