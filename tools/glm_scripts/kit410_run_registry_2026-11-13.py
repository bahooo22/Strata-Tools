"""Реестр прогонов kit-release.yml: номер, id, состав, итог и длительность.

Нужен потому, что в README-паре комплекта числа приёмки привязаны к артефактам (`kit-release-6.zip`,
`kit-release-11`), а не к id прогонов: без этого соответствия два разных размера архива
(852 155 223 и 852 112 426 байта) читаются как противоречие в одном документе, хотя относятся к
разным сборкам.

Код выхода: 0 - реестр построен и запрошенный номер в нём есть; 1 - реестр построен, но такого
номера нет; 2 - реестр не получен (ответ не 200 или пуст), то есть проверка не состоялась.
"""
import json
import subprocess
import sys
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/Strata"
WF = "kit-release.yml"
WANT = int(sys.argv[1]) if len(sys.argv) > 1 else 0


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True)
    for line in (p.stdout or "").splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    return None


def seconds(a, b):
    from datetime import datetime, timezone
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    try:
        da = datetime.strptime(a, fmt).replace(tzinfo=timezone.utc)
        db = datetime.strptime(b, fmt).replace(tzinfo=timezone.utc)
    except Exception:
        return None
    return int((db - da).total_seconds())


def main():
    tok = token()
    if not tok:
        print("РЕЕСТР НЕ СОСТОЯЛСЯ: токен не получен")
        return 2
    url = "%s/repos/%s/actions/workflows/%s/runs?per_page=50" % (API, REPO, WF)
    req = urllib.request.Request(url, headers={
        "User-Agent": "kit-run-registry", "Accept": "application/vnd.github+json",
        "Authorization": "token " + tok})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            body = json.loads(resp.read() or b"{}")
    except Exception as e:
        print("РЕЕСТР НЕ СОСТОЯЛСЯ: %r" % (e,))
        return 2
    runs = body.get("workflow_runs") or []
    print("прогонов в ответе: %d (всего по API: %s)" % (len(runs), body.get("total_count")))
    if not runs:
        print("РЕЕСТР НЕ СОСТОЯЛСЯ: пустой список")
        return 2
    print("%-6s %-13s %-11s %-9s %-8s %-9s %s"
          % ("№", "id", "состояние", "итог", "время", "запуск", "состав"))
    found = None
    for r in sorted(runs, key=lambda x: x.get("run_number") or 0):
        dur = seconds(r.get("created_at") or "", r.get("updated_at") or "")
        line = "%-6s %-13s %-11s %-9s %-8s %-9s %s" % (
            r.get("run_number"), r.get("id"), r.get("status"), r.get("conclusion"),
            ("%d с" % dur) if dur else "-", (r.get("event") or "")[:9],
            (r.get("name") or "")[:28])
        print(line)
        if r.get("run_number") == 6:
            found = r
    if WANT:
        hit = [r for r in runs if r.get("run_number") == WANT]
        if not hit:
            print("НЕТ ПРОГОНА №%d в реестре" % WANT)
            return 1
        r = hit[0]
        print("прогон №%d: id=%s head_sha=%s" % (WANT, r.get("id"), r.get("head_sha")))
    if found:
        print("ПРОГОН №6: id=%s event=%s ветка=%s" % (found.get("id"), found.get("event"), found.get("head_branch")))
        print("head_sha=%s" % found.get("head_sha"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
