"""workflow_dispatch для CI-ноги в форке и печать запущенного прогона.

    python -X utf8 E:/tmp/kit368_dispatch.py <repo> <workflow-file> <ref> [arch]

Токен из credential helper, не печатается. После POST перечитывает прогоны и печатает
run id / run_number / status по совпадению workflow+ref: ответ на dispatch пустой (204),
поэтому «прогон существует» меряется отдельным GET, а кодом возврата POST.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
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


def req(tok: str, method: str, url: str, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    r = urllib.request.Request(url, data=data, method=method, headers={
        "User-Agent": "strata-harness/1.0",
        "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + tok,
        "X-GitHub-Api-Version": "2022-11-28",
    })
    try:
        with urllib.request.urlopen(r, timeout=60) as resp:
            body = resp.read().decode("utf-8", "replace")
            return resp.status, body
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:400]
    except Exception as e:
        return -1, "%s: %s" % (type(e).__name__, e)


def main() -> int:
    repo, wf, ref = sys.argv[1], sys.argv[2], sys.argv[3]
    arch = sys.argv[4] if len(sys.argv) > 4 else "86"
    tok = token()
    rc, body = req(tok, "POST",
                   "https://api.github.com/repos/%s/actions/workflows/%s/dispatches" % (repo, wf),
                   {"ref": ref, "inputs": {"arch": arch}})
    print("POST dispatch rc=%s body=%s" % (rc, body[:200]))
    if rc not in (200, 204):
        return 1
    seen = None
    for _ in range(20):
        rc, body = req(tok, "GET",
                       "https://api.github.com/repos/%s/actions/runs?per_page=30" % repo)
        if rc != 200:
            print("GET runs rc=%s %s" % (rc, body[:200]))
            return 1
        for run in json.loads(body).get("workflow_runs", []):
            if run["name"].startswith("Kit") and run["head_branch"] == ref:
                cur = (run["id"], run["run_number"], run["event"], run["status"],
                       str(run["conclusion"]), run["created_at"], run["html_url"])
                if seen is None or cur[0] > seen[0]:
                    seen = cur
        if seen:
            break
        time.sleep(3)
    if not seen:
        print("прогон не найден в списке за 60 с")
        return 1
    print("run id=%s #%s event=%s status=%s conclusion=%s created=%s" % seen[:6])
    print("url=%s" % seen[6])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
