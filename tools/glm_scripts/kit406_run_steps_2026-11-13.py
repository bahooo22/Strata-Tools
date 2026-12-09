"""Шаги прогона сборки и публикации комплекта: где сейчас и что уже красно.

Нужно через минуты после запуска, а не через два часа: workflow построен так, что сначала идут
дешёвые гейты (контроль входных файлов, переносимость текстов, существование релиза), и отказ
любого из них виден сразу. Мерка печатает статус каждого шага с временами и различает
«прогон идёт», «прогон завершён успешно», «есть красный шаг».

Коды: 2 - токен не получен или прогон не читается (проверка не состоялась);
1 - есть завершившийся прогон с conclusion != success; 0 - прогон идёт без красных шагов
или завершился успешно.
"""
import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/Strata"
RUN = (sys.argv[1] if len(sys.argv) > 1 else "43444961732")
OUT = r"E:/tmp/kit406_run_%s.json" % RUN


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
        "User-Agent": "kit-run-steps", "Accept": "application/vnd.github+json",
        "Authorization": "token " + tok})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, {"_error": e.read().decode("utf-8", "replace")[:300]}
    except Exception as e:
        return None, {"_error": repr(e)}


def dur(a, b):
    if not a or not b:
        return "-"
    from datetime import datetime
    f = "%Y-%m-%dT%H:%M:%SZ"
    return "%d с" % int((datetime.strptime(b, f) - datetime.strptime(a, f)).total_seconds())


def main():
    tok = token()
    if not tok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: токен не получен")
        return 2
    st, r = get(tok, "%s/repos/%s/actions/runs/%s" % (API, REPO, RUN))
    if st != 200 or "id" not in r:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: прогон %s не читается (status=%s %s)"
              % (RUN, st, r.get("_error", "")))
        return 2
    print("прогон %s номер=%s event=%s ref=%s status=%s conclusion=%s"
          % (r["id"], r.get("run_number"), r.get("event"), r.get("head_branch"),
             r.get("status"), r.get("conclusion")))
    print("время прогона: %s -> %s = %s (создан %s)"
          % (r.get("created_at"), r.get("updated_at"),
             dur(r.get("created_at"), r.get("updated_at")), r.get("run_started_at")))
    st2, jobs = get(tok, "%s/repos/%s/actions/runs/%s/jobs" % (API, REPO, RUN))
    if st2 != 200:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: работы прогона не читаются (status=%s)" % st2)
        return 2
    rows = []
    red = []
    for jb in (jobs.get("jobs") or []):
        print("работа %s: status=%s conclusion=%s %s -> %s = %s"
              % (jb.get("name"), jb.get("status"), jb.get("conclusion"),
                 jb.get("started_at"), jb.get("completed_at"),
                 dur(jb.get("started_at"), jb.get("completed_at"))))
        for s in (jb.get("steps") or []):
            rows.append(s)
            mark = s.get("conclusion") or s.get("status")
            print("  %2s. %-58s %-11s %s -> %s = %s"
                  % (s.get("number"), (s.get("name") or "")[:58], mark,
                     s.get("started_at"), s.get("completed_at"),
                     dur(s.get("started_at"), s.get("completed_at"))))
            if s.get("conclusion") in ("failure", "cancelled", "timed_out"):
                red.append("шаг %s %s" % (s.get("number"), s.get("name")))
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"run": r, "jobs": jobs}, fh, ensure_ascii=False, indent=1)
    print("шагов: %d, красных: %d - сводка %s" % (len(rows), len(red), OUT))
    if red:
        for x in red:
            print("ВНИМАНИЕ: %s" % x)
        return 1
    if r.get("status") == "completed" and r.get("conclusion") != "success":
        print("ВНИМАНИЕ: прогон завершён с conclusion=%s" % r.get("conclusion"))
        return 1
    print("ИТОГ: красных шагов нет, статус прогона %s" % r.get("status"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
