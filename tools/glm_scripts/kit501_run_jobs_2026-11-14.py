"""Печать шагов прогона Actions и хвоста лога упавшего шага.

    python -X utf8 kit501_run_jobs.py <owner/repo> <run-id> [строк]

Токен из git credential helper, не печатается. Для каждого job печатает имя и статус шагов;
у упавшего шага пытается скачать лог (/jobs/<id>/logs отдаёт 302 на подписанный URL, и fetch
идёт БЕЗ заголовка Authorization - иначе Azure отвечает ошибкой). Печатает последние N строк.
Код возврата: 0 - прочитано, 1 - не удалось получить jobs.
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.error
import urllib.request


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("нет пароля в credential helper")


def api(tok: str, url: str):
    r = urllib.request.Request(url, headers={
        "User-Agent": "strata-harness/1.0",
        "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + tok,
        "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(r, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def main() -> int:
    repo, run_id = sys.argv[1], sys.argv[2]
    tail = int(sys.argv[3]) if len(sys.argv) > 3 else 40
    tok = token()
    try:
        jobs = api(tok, "https://api.github.com/repos/%s/actions/runs/%s/jobs" % (repo, run_id)).get("jobs", [])
    except urllib.error.HTTPError as e:
        print("jobs rc=%s %s" % (e.code, e.read().decode("utf-8", "replace")[:200]))
        return 1
    for job in jobs:
        print("job: %s | %s | %s" % (job.get("name"), job.get("status"), job.get("conclusion")))
        failed = []
        for st in job.get("steps", []):
            print("  step %-45s %-10s %s" % (st.get("name"), st.get("status"), st.get("conclusion")))
            if st.get("conclusion") == "failure":
                failed.append(st)
        if not failed:
            continue
        url = "https://api.github.com/repos/%s/actions/jobs/%s/logs" % (repo, job["id"])

        # /logs отвечает 302 на подписанный URL Azure; заголовок Authorization на этот хост
        # передавать нельзя - Azure отвечает 401 InvalidAuthenticationInfo (проверено 14.11).
        class NoAuthRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                new = super().redirect_request(req, fp, code, msg, headers, newurl)
                if new is not None:
                    new.remove_header("Authorization")
                    new.remove_header("X-GitHub-Api-Version")
                return new

        opener = urllib.request.build_opener(NoAuthRedirect)
        req = urllib.request.Request(url, headers={
            "User-Agent": "strata-harness/1.0", "Accept": "application/vnd.github+json",
            "Authorization": "Bearer " + tok, "X-GitHub-Api-Version": "2022-11-28"})
        try:
            with opener.open(req, timeout=60) as resp:
                text = resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            print("  log rc=%s %s" % (e.code, e.read().decode("utf-8", "replace")[:160]))
            continue
        lines = [ln for ln in text.splitlines() if ln.strip()]
        for i, ln in enumerate(lines):
            if "ОТКАЗ" in ln:
                print("  --- отказ и следующие 16 строк ---")
                for ctx in lines[i:i + 17]:
                    print("  ! " + ctx[:400])
                break
        errs = [ln for ln in lines if ("##[error]" in ln or "::error" in ln)]
        print("  --- строки ошибок (%d) ---" % len(errs))
        for ln in errs[:40]:
            print("  ! " + ln[:400])
        print("  --- хвост лога (%d строк) ---" % tail)
        for ln in lines[-tail:]:
            print("  | " + ln[:300])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
