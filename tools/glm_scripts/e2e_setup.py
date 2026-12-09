import json, urllib.request, urllib.parse, urllib.error

def tok(cid, secret, scope, res):
    b = urllib.parse.urlencode({"grant_type":"client_credentials","client_id":cid,
        "client_secret":secret,"scope":scope,"resource":res}).encode()
    return json.load(urllib.request.urlopen(urllib.request.Request("http://identity:10001/connect/token", data=b, method="POST"), timeout=20))["access_token"]

def call(method, url, at, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    r.add_header("Authorization", "Bearer " + at)
    if data: r.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(r, timeout=30) as x: return x.status, x.read()[:400].decode()
    except urllib.error.HTTPError as e: return e.code, e.read()[:400].decode()

t_src = tok("tezam.parser.bot.admin", "bot-admin-secret-change-in-prod", "tezam.parser.bot.admin", "http://localhost:10006")
t_wf  = tok("tezam.parser.core", "core-secret-change-in-prod", "tezam.parser.core", "http://localhost:10007")

st, body = call("POST", "http://sources:10006/api/v1/sources/", t_src, {
    "Type": 1, "Name": "E2E Example Site", "Identifier": "https://example.com",
    "Description": "E2E pipeline test source", "Language": "en", "IsActive": True})
print("1) source:", st, body[:250])
sid = json.loads(body)["result"]["id"] if st == 201 else None
print("   sourceId:", sid)

st, body = call("POST", "http://workflow:10007/api/v1/workflow-jobs/templates", t_wf, {
    "SourceId": sid, "SourceType": 1, "Name": "E2E Template", "Priority": 0})
print("2) template:", st, body[:250])
tid = json.loads(body)["result"]["id"] if st == 201 else None
print("   templateId:", tid)

corr = "e2e-manual-20260919"
st, body = call("POST", "http://workflow:10007/api/v1/workflow-jobs/instances/from-template", t_wf, {
    "TemplateId": tid, "SourceId": sid, "SourceType": 1, "CorrelationId": corr, "Priority": 0})
print("3) instance:", st, body[:300])
