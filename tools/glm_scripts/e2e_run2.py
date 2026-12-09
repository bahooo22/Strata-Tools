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
        with urllib.request.urlopen(r, timeout=30) as x: return x.status, x.read()[:250].decode()
    except urllib.error.HTTPError as e: return e.code, e.read()[:250].decode()

t_wf  = tok("tezam.parser.core", "core-secret-change-in-prod", "tezam.parser.core", "http://localhost:10007")
corr = "e2e-manual-run12"
st, body = call("POST", "http://workflow:10007/api/v1/workflow-jobs/instances/from-template", t_wf, {
    "TemplateId": "181f833e-bcb0-42b7-95aa-05827bf97151",
    "SourceId": "55a82e9b-c8ba-4b3a-ba8b-bb09ac91e496",
    "SourceType": 1, "CorrelationId": corr, "Priority": 0})
print("instance:", st, body[:200])
