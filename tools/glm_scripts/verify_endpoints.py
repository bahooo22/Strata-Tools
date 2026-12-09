import json
import urllib.request
import urllib.error
import urllib.parse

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
        return e.code, e.read()[:200].decode("utf-8", "replace")
    except Exception as e:
        return "ERR", f"{type(e).__name__}: {e}"


def call(url, at=None):
    req = urllib.request.Request(url, method="GET")
    if at:
        req.add_header("Authorization", "Bearer " + at)
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, r.read()[:300].decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:300].decode("utf-8", "replace")
    except Exception as e:
        return "ERR", f"{type(e).__name__}: {e}"


st, t_core = token("tezam.parser.core", "core-secret-change-in-prod", "tezam.parser.core", "http://localhost:10006")
print(f"token(core -> 10006): {st} {t_core[:25] if isinstance(t_core, str) else t_core}")
st, t_ai = token("tezam.parser.bot.admin", "bot-admin-secret-change-in-prod", "tezam.parser.bot.admin", "http://localhost:10003")
print(f"token(bot.admin -> 10003): {st}")
st, t_wf = token("tezam.parser.core", "core-secret-change-in-prod", "tezam.parser.core", "http://localhost:10007")
print(f"token(core -> 10007): {st}")

CHECKS = [
    # пагинация без ?pageSize — раньше 400, теперь 200
    ("http://sources:10006/api/v1/sources/paged/0", t_core),
    ("http://sources:10006/api/v1/sources/deleted/paged/0", t_core),
    ("http://core:10002/api/v1/parsed-contents/paged/0", t_core),
    ("http://core:10002/api/v1/raw-contents/paged/0", t_core),
    ("http://workflow:10007/api/v1/content-tasks/paged/0", t_wf),
    ("http://workflow:10007/api/v1/workflow-jobs/templates/paged/0", t_wf),
    ("http://workflow:10007/api/v1/workflow-jobs/instances/paged/0", t_wf),
    # AI-эндпоинты — раньше 500 (scoped из root provider)
    ("http://aiservice:10003/api/v1/ai/prompts/", t_ai),
    ("http://aiservice:10003/api/v1/ai/providers/", t_ai),
    # негативные проверки: валидация audience должна работать, а не быть отключённой
    ("http://sources:10006/api/v1/sources/paged/0", None),
    ("http://sources:10006/api/v1/sources/paged/0", t_ai),
]

for url, at in CHECKS:
    st, body = call(url, at)
    print(f"\n--- {url} token={'none' if at is None else ('own' if at == t_core else 'foreign')} -> {st}\n{body}")
