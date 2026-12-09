"""Проверка service-to-service авторизации внутри docker-сети (запуск: docker run -i --rm --network ... python:3.12-slim python - < этот файл)."""
import json
import urllib.request
import urllib.error

IDENTITY = "http://identity:10001/connect/token"


def token(client_id, secret, scope, resource):
    body = urllib.parse.urlencode({
        "grant_type": "client_credentials", "client_id": client_id,
        "client_secret": secret, "scope": scope, "resource": resource,
    }).encode()
    req = urllib.request.Request(IDENTITY, data=body, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.load(r)["access_token"]
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read()).get("error_description", "")


def call(url, at=None):
    req = urllib.request.Request(url, method="GET")
    if at:
        req.add_header("Authorization", "Bearer " + at)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception as e:  # noqa: BLE001
        return f"ERR {type(e).__name__}: {e}"


import urllib.parse  # noqa: E402

CASES = [
    ("core -> Sources", "tezam.parser.core", "core-secret-change-in-prod", "tezam.parser.core",
     "http://localhost:10006", "http://sources:10006/api/v1/sources/paged/0", 200),
    ("core -> Workflow", "tezam.parser.core", "core-secret-change-in-prod", "tezam.parser.core",
     "http://localhost:10007", "http://workflow:10007/api/v1/content-tasks/paged/0", 200),
    ("workflow -> Core", "tezam.parser.workflow", "workflow-secret-change-in-prod", "tezam.parser.workflow",
     "http://localhost:10002", "http://core:10002/api/v1/parsed-contents/paged/0", 200),
    ("bot.admin -> Publishing", "tezam.parser.bot.admin", "bot-admin-secret-change-in-prod", "tezam.parser.bot.admin",
     "http://localhost:10005", "http://publishing:10005/api/v1/channels/", 200),
    ("bot.admin -> AI", "tezam.parser.bot.admin", "bot-admin-secret-change-in-prod", "tezam.parser.bot.admin",
     "http://localhost:10003", "http://aiservice:10003/api/v1/ai/prompts/", 200),
    ("NEG: wrong aud -> Workflow", "tezam.parser.core", "core-secret-change-in-prod", "tezam.parser.core",
     "http://localhost:10006", "http://workflow:10007/api/v1/content-tasks/paged/0", 401),
    ("NEG: anonymous -> Sources", None, None, None, None,
     "http://sources:10006/api/v1/sources/paged/0", 401),
]

fails = 0
for name, cid, sec, scope, res, url, want in CASES:
    if cid:
        st, at = token(cid, sec, scope, res)
        if st != 200:
            print(f"{'FAIL':5} {name}: token {st} {at}")
            fails += 1
            continue
        got = call(url, at)
    else:
        got = call(url)
    ok = got == want
    fails += 0 if ok else 1
    print(f"{'OK    ' if ok else 'FAIL  '} {name}: token=200 call={got} want={want}")

print(f"\nитого падений: {fails}")
