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
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)["access_token"]


def call(method, url, at, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", "Bearer " + at)
    if data:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:400].decode("utf-8", "replace")
    except Exception as e:
        return "ERR", f"{type(e).__name__}: {e}"


def show(label, res, limit=160):
    st, body = res
    print(f"{label:34} -> {st}  {body[:limit]}")
    return st, body


t_core = token("tezam.parser.core", "core-secret-change-in-prod", "tezam.parser.core", "http://localhost:10002")
t_src = token("tezam.parser.core", "core-secret-change-in-prod", "tezam.parser.core", "http://localhost:10006")
t_wf = token("tezam.parser.core", "core-secret-change-in-prod", "tezam.parser.core", "http://localhost:10007")
t_ai = token("tezam.parser.bot.admin", "bot-admin-secret-change-in-prod", "tezam.parser.bot.admin", "http://localhost:10003")

PR = "http://aiservice:10003/api/v1/ai/prompts"


def prompts():
    _, b = call("GET", PR + "/", t_ai)
    return json.loads(b)["result"]


def defaults_of(rows):
    cats = sorted({(p["category"], p["language"]) for p in rows})
    return {f"{c}/{l}": sorted(p["name"] for p in rows if p["category"] == c and p["language"] == l and p["isDefault"])
            for c, l in cats}


print("== 1. Пагинация с фильтрами (поиск/статус) ==")
show("core parser-jobs/paged/0", call("GET", "http://core:10002/api/parser-jobs/paged/0", t_core))
show("core raw-contents search=tg", call("GET", "http://core:10002/api/v1/raw-contents/paged/0?search=tg", t_core))
show("core raw-contents status=3", call("GET", "http://core:10002/api/v1/raw-contents/paged/0?status=3&pageSize=5", t_core))
show("sources paged search=test", call("GET", "http://sources:10006/api/v1/sources/paged/0?search=test", t_src))
show("sources paged type=0", call("GET", "http://sources:10006/api/v1/sources/paged/0?type=0&pageSize=5", t_src))
show("workflow content-tasks search=x", call("GET", "http://workflow:10007/api/v1/content-tasks/paged/0?search=x", t_wf))
show("workflow instances status=1", call("GET", "http://workflow:10007/api/v1/workflow-jobs/instances/paged/0?status=1", t_wf))

print("\n== 2. Промпты: ДО ==")
rows = prompts()
before = defaults_of(rows)
for p in rows:
    print(f"  {p['category']:14} {p['language']:3} {p['name']:22} isDefault={p['isDefault']} priority={p['priority']}")
print("  defaults:", json.dumps(before, ensure_ascii=False))

print("\n== 3. CRUD промпта (раньше 500 из-за нетранслируемогоpredicate) ==")
tmp = "smoke_custom_tmp"
show("POST   /prompts", call("POST", PR + "/", t_ai, {
    "name": tmp, "category": "Custom", "template": "smoke {text}", "language": "all",
    "priority": 99, "description": "smoke test"}))
show("PUT    /prompts/{tmp}", call("PUT", PR + f"/{tmp}", t_ai, {
    "template": "smoke edited {text}", "language": "all", "priority": 98,
    "description": "edited", "isActive": True}))
rows = prompts()
edited = [p for p in rows if p["name"] == tmp]
print("  после PUT:", json.dumps(edited, ensure_ascii=False)[:260])
show("PUT    /prompts/{tmp}/default", call("PUT", PR + f"/{tmp}/default", t_ai))
print("  defaults после set-default:", json.dumps(defaults_of(prompts()), ensure_ascii=False))
show("DELETE /prompts/{tmp}", call("DELETE", PR + f"/{tmp}", t_ai))
show("PUT    /prompts/{nesuschestvuet}", call("PUT", PR + "/no_such_prompt_xyz", t_ai))
show("DELETE /prompts/{nesuschestvuet}", call("DELETE", PR + "/no_such_prompt_xyz", t_ai))

print("\n== 4. Восстановление прежних default ==")
for key, names in before.items():
    for n in names:
        show(f"restore {key}/{n}", call("PUT", PR + f"/{n}/default", t_ai))
rows = prompts()
after = defaults_of(rows)
print("  defaults финал:", json.dumps(after, ensure_ascii=False))
print("  СОВПАДАЕТ С ИСХОДНЫМ:", after == before)

print("\n== 5. Негативные проверки ==")
t_wrong = token("tezam.parser.core", "core-secret-change-in-prod", "tezam.parser.core", "http://localhost:10006")
show("POST prompts чужим aud", call("POST", PR + "/", t_wrong, {"name": "x", "category": "Custom", "template": "t"}))
show("POST prompts без токена", call("POST", PR + "/", "", {"name": "x", "category": "Custom", "template": "t"}))
show("POST prompt дубликат", call("POST", PR + "/", t_ai, {"name": "default_classify", "category": "Custom", "template": "t"}))
