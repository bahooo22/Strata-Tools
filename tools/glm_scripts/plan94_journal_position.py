# Мерка позиции записи слота в журнале трека: сколько записей, какой по счёту слот, сверка со state.json.
import argparse, hashlib, json, os, pathlib, subprocess, sys

TRACK = pathlib.Path("C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox")
# workflow.py живёт в каноне, а не в песочнице трека: в TRACK его нет, и вызов даёт ложный rc=2.
WF = pathlib.Path("C:/Projects/Strata-3060Ti/engine/tools/workflow/workflow.py")
PY = sys.executable


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-id", default="LOG-DISTILL-94")
    ap.add_argument("--name", default="PATCH")
    ap.add_argument("--author", default="H")
    a = ap.parse_args()
    print("workflow.py существует: %s" % os.path.exists(str(WF)))
    raw = (TRACK / "docs" / "workflow" / "events.jsonl").read_bytes()
    rows = [r for r in raw.split(b"\n") if r]
    print("журнал: %d Б | записей %d | CR %d | финальный LF %s"
          % (len(raw), len(rows), raw.count(b"\r"), "есть" if raw.endswith(b"\n") else "нет"))
    hits = []
    for i, r in enumerate(rows, 1):
        o = json.loads(r)
        if o.get("name") == a.name and o.get("actor") == a.author:
            hits.append((i, o))
    for i, o in hits[-3:]:
        print("позиция %d из %d | time %s | event %s | actor %s | name %s | path %s"
              % (i, len(rows), o.get("time"), o.get("event"), o.get("actor"), o.get("name"), o.get("path")))
    print("всего записей name=%s actor=%s: %d" % (a.name, a.author, len(hits)))
    st = json.loads((TRACK / "docs" / "workflow" / "state.json").read_bytes())
    slot = st["tasks"][a.task_id]["artifacts"].get(a.name)
    print("state.json слот %s: %s" % (a.name, json.dumps(slot, ensure_ascii=False)))
    if slot:
        f = TRACK / slot["path"]
        digest = hashlib.sha256(f.read_bytes()).hexdigest() if f.exists() else "-"
        print("носитель: %s | %s | %d Б | sha12 %s | записанный sha == файловый: %s"
              % (f, "есть" if f.exists() else "НЕТ", f.stat().st_size if f.exists() else -1,
                 digest[:12], str(slot.get("sha256") == digest)))
    v = subprocess.run([PY, "-X", "utf8", str(WF), "validate", "--repo", str(TRACK), "--task-id", a.task_id],
                       capture_output=True, text=True, encoding="utf-8")
    print("validate rc=%d | stdout: %s" % (v.returncode, (v.stdout or "").strip().splitlines()[-3:]))


main()
