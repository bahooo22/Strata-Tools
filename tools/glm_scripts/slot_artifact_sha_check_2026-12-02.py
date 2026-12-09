import json, hashlib, os, sys

TID = sys.argv[2] if len(sys.argv) > 2 else "DOC-MMD-THEME"
MARKS = ("r10", "r9", "under45", "15.1", "66.34")
s = sys.argv[1]
st = json.load(open(os.path.join(s, "docs/workflow/state.json"), encoding="utf-8"))
tasks = st["tasks"]
t = tasks[TID] if isinstance(tasks, dict) else next(x for x in tasks if x["taskId"] == TID)
print("task=%s gate=%s review=%s" % (TID, t.get("gate"), (t.get("review") or {}).get("verdict")))
rows = 0
bad = 0
for name, a in sorted(t.get("artifacts", {}).items()):
    p = a.get("path") or a.get("file") or ""
    full = p if os.path.isabs(p) else os.path.join(s, p)
    ok = os.path.isfile(full)
    blob = open(full, "rb").read() if ok else b""
    disk = hashlib.sha256(blob).hexdigest()[:12] if ok else "MISSING"
    reg = str(a.get("sha256"))[:12]
    txt = blob.decode("utf-8", "replace")
    marks = " ".join("%sx%d" % (k, txt.count(k)) for k in MARKS)
    rows += 1
    bad += 0 if reg == disk else 1
    print("%-20s author=%s reg=%s disk=%s equal=%s | %s" % (name, a.get("author"), reg, disk, reg == disk, marks))
print("artifacts=%s sha_mismatch=%s" % (rows, bad))
