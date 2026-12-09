import hashlib
import json
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8")

JOURNAL = pathlib.Path(
    r"C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox/docs/workflow/events.jsonl"
)
note_file = pathlib.Path(sys.argv[1])
want_type = sys.argv[2] if len(sys.argv) > 2 else None

text = note_file.read_text(encoding="utf-8")
expected = text.rstrip("\r\n")
rows = []
for line in JOURNAL.read_text(encoding="utf-8").splitlines():
    if line.strip():
        rows.append(json.loads(line))

def ev_type(row):
    return row.get("event") or row.get("type")


picked = None
for idx, r in enumerate(rows, 1):
    if want_type is None or ev_type(r) == want_type:
        picked = (idx, r)

if picked is None:
    print("СОБЫТИЕ НЕ НАЙДЕНО:", want_type)
    sys.exit(1)

idx, r = picked
got = str(r.get("note") or "")
print(
    "событие", idx, "| type", ev_type(r), "| actor", str(r.get("actor"))[:14],
    "| at", r.get("time") or r.get("ts") or r.get("at"),
)
print("файл:", len(expected), "симв.", "| событие:", len(got), "симв.")
print("sha файла:", hashlib.sha256(expected.encode("utf-8")).hexdigest()[:12])
print("sha события:", hashlib.sha256(got.encode("utf-8")).hexdigest()[:12])
print("РАВНО" if got == expected else "РАСХОЖДЕНИЕ")
if got != expected:
    for i, (a, b) in enumerate(zip(expected, got)):
        if a != b:
            print("первое расхождение на", i, repr(expected[i - 30:i + 30]), "|", repr(got[i - 30:i + 30]))
            break
