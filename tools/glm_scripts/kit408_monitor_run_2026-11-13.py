"""Монитор прогона сборки и публикации комплекта: печатает только перемены.

Каждая строка stdout - событие. Строка печатается ровно когда статус шага изменился с прошлого
съёма либо когда завершился весь прогон: молчание означает «ничего не изменилось», а не «сдохло».
Компиляция двух движков занимает полтора-два часа, поэтому интервал съёма 120 с - дешёвый GET
к /actions/runs/{id}/jobs, без скачивания логов.

Код выхода: 0 - прогон завершён успешно; 1 - завершён с другой conclusion; 2 - прогон не читается
или истёк общий лимит ожидания (проверка не состоялась).
"""
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/Strata"
RUN = sys.argv[1] if len(sys.argv) > 1 else "43444961732"
POLL_S = int(sys.argv[2]) if len(sys.argv) > 2 else 120
DEADLINE_S = float(sys.argv[3]) if len(sys.argv) > 3 else 3 * 3600


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True)
    for line in (p.stdout or "").splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    return None


def get(tok, url):
    req = urllib.request.Request(url, headers={
        "User-Agent": "kit-monitor", "Accept": "application/vnd.github+json",
        "Authorization": "token " + tok})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, {"_error": e.read().decode("utf-8", "replace")[:200]}
    except Exception as e:
        return None, {"_error": repr(e)}


def steps(tok):
    st, jobs = get(tok, "%s/repos/%s/actions/runs/%s/jobs" % (API, REPO, RUN))
    if st != 200:
        return None
    out = {}
    for jb in (jobs.get("jobs") or []):
        for s in (jb.get("steps") or []):
            if s.get("name", "").startswith("Post "):
                continue
            out[str(s["number"])] = (s.get("name") or "")[:56], (s.get("conclusion") or s.get("status"))
    return out


def main():
    tok = token()
    if not tok:
        print("МОНИТОР НЕ СОСТОЯЛСЯ: токен не получен", flush=True)
        return 2
    st, r = get(tok, "%s/repos/%s/actions/runs/%s" % (API, REPO, RUN))
    if st != 200:
        print("МОНИТОР НЕ СОСТОЯЛСЯ: прогон %s не читается (status=%s)" % (RUN, st), flush=True)
        return 2
    print("старт: прогон %s номер %s, %s" % (RUN, r.get("run_number"), r.get("status")), flush=True)
    seen = {}
    t0 = time.time()
    while time.time() - t0 < DEADLINE_S:
        cur = steps(tok)
        if cur is None:
            print("съём не удался (работы прогона не читаются) - продолжаю", flush=True)
        else:
            for num in sorted(cur, key=int):
                name, state = cur[num]
                if seen.get(num) != state:
                    print("шаг %s [%s] %s" % (num, state, name), flush=True)
                    seen[num] = state
        st2, r2 = get(tok, "%s/repos/%s/actions/runs/%s" % (API, REPO, RUN))
        if st2 == 200 and r2.get("status") == "completed":
            print("ПРОГОН ЗАВЕРШЁН: conclusion=%s, всего %d с"
                  % (r2.get("conclusion"), time.time() - t0), flush=True)
            return 0 if r2.get("conclusion") == "success" else 1
        time.sleep(POLL_S)
    print("МОНИТОР ИСТЁК: прогон не завершился за %d с - проверка не состоялась" % DEADLINE_S,
          flush=True)
    return 2


if __name__ == "__main__":
    sys.exit(main())
