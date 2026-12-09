"""Ожидание конца прогона 43422717479: печатает строку только когда есть изменение.

Мониторит номер и статус текущего шага, а не поле updated_at: у идущего прогона оно отстаёт
на десятки минут (замер 13.11: 12:19:18Z при работающем шаге 10). Молчание = ничего не
поменялось; rc=2 означает «прогон не дождались», а не «прогон упал».
"""
import json
import sys
import time
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/Strata"
RUN = "43422717479"
DEADLINE_S = 100 * 60
POLL_S = 120


def token():
    p = __import__("subprocess").run(["git", "credential", "fill"],
                                     input="protocol=https\nhost=github.com\n\n",
                                     capture_output=True, text=True)
    for line in (p.stdout or "").splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    return None


def get(url, tok):
    r = urllib.request.Request(url, headers={"User-Agent": "kit-wait", "Accept": "application/vnd.github+json",
                                             "Authorization": "token " + tok})
    try:
        with urllib.request.urlopen(r, timeout=120) as resp:
            return resp.status, json.loads(resp.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception as e:
        print("СБОЙ СЪЁМКИ: %r" % (e,))
        return 0, None


def current(job):
    steps = [s for s in (job.get("steps") or []) if s.get("status") != "completed"]
    s = steps[0] if steps else None
    return (s.get("number"), s.get("status"), s.get("conclusion")) if s else (None, None, None)


def main():
    tok = token()
    if not tok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: токен не получен")
        return 2
    end = time.time() + DEADLINE_S
    seen = None
    while time.time() < end:
        st, r = get("%s/repos/%s/actions/runs/%s" % (API, REPO, RUN), tok)
        if st != 200:
            print("СБОЙ СЪЁМКИ: run HTTP %s" % st)
            time.sleep(POLL_S)
            continue
        st, jobs = get("%s/repos/%s/actions/runs/%s/jobs" % (API, REPO, RUN), tok)
        job = (jobs.get("jobs") or [None])[0] if st == 200 else None
        cur = current(job) if job else (None, None, None)
        key = (r.get("status"), r.get("conclusion"), cur)
        if key != seen:
            seen = key
            print("%s run=%s/%s шаг=%s" % (time.strftime("%H:%M:%SZ", time.gmtime()),
                                           r.get("status"), r.get("conclusion") or "-", cur), flush=True)
        if r.get("status") == "completed":
            print("ИТОГ: прогон %s/%s url=%s" % (r.get("status"), r.get("conclusion"), r.get("html_url")), flush=True)
            return 0 if r.get("conclusion") == "success" else 1
        time.sleep(POLL_S)
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: прогон не завершился за %d минут" % (DEADLINE_S // 60))
    return 2


if __name__ == "__main__":
    sys.exit(main())
