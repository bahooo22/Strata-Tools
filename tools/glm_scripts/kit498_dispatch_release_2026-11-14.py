"""workflow_dispatch kit-release.yml с тегом существующего релиза.

    python -X utf8 kit498_dispatch_release.py <owner/repo> <tag> [ref]

Токен берётся из git credential helper и не печатается. Ответ на dispatch пустой (204),
поэтому «прогон существует» меряется отдельным GET: ищем последний run нужного workflow
на этом ref и печатаем id, номер, статус. Код возврата: 0 - прогон найден, 1 - POST или
поиск не удались.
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
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:400]
    except Exception as e:
        return -1, "%s: %s" % (type(e).__name__, e)


def main() -> int:
    repo, tag = sys.argv[1], sys.argv[2]
    ref = sys.argv[3] if len(sys.argv) > 3 else "main"
    tok = token()
    rc, body = req(tok, "POST",
                   "https://api.github.com/repos/%s/actions/workflows/kit-release.yml/dispatches" % repo,
                   {"ref": ref, "inputs": {"tag": tag}})
    print("POST dispatch rc=%s body=%s" % (rc, body[:200]))
    if rc not in (200, 204):
        return 1
    for attempt in range(20):
        time.sleep(9)
        rc, body = req(tok, "GET", "https://api.github.com/repos/%s/actions/runs?per_page=20" % repo)
        if rc != 200:
            print("GET runs rc=%s %s" % (rc, body[:200]))
            continue
        runs = json.loads(body).get("workflow_runs", [])
        ours = [r for r in runs if r.get("name") == "Portable kit release"
                and r.get("head_branch") == ref]
        if ours:
            r = ours[0]
            print("run id=%s number=%s status=%s conclusion=%s head_sha=%s created=%s"
                  % (r["id"], r["run_number"], r["status"], r.get("conclusion"),
                     r["head_sha"][:12], r["created_at"]))
            return 0
        print("попытка %d: прогонов Kit release на %s пока нет" % (attempt + 1, ref))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
