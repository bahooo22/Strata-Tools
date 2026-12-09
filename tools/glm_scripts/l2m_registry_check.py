"""Сверка слотов реестра LOG2MD-CONVERTER: запись == диск, размер, строки, автор, recordedAt.
Опции: --task <ID> (по умолчанию LOG2MD-CONVERTER), --journal N (показать строки журнала вокруг N)."""
import datetime
import hashlib
import json
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
SB = "C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def main():
    task = "LOG2MD-CONVERTER"
    if "--task" in sys.argv:
        task = sys.argv[sys.argv.index("--task") + 1]
    st = json.load(open(SB + "/docs/workflow/state.json", encoding="utf-8"))
    t = st["tasks"][task]
    print("task:", task, "| gate:", t.get("gate"), "| base:", str(t.get("baseSha"))[:7])
    rv = t.get("review") or {}
    print("review:", rv.get("verdict"), "| reviewer:", str(rv.get("reviewer"))[:8], "| at:", str(rv.get("at"))[:19])
    bad = 0
    for k in sorted(t.get("artifacts") or {}):
        r = t["artifacts"][k] or {}
        rel = str(r.get("path")).replace("\\", "/")
        p = os.path.join(SB, rel)
        exist = os.path.exists(p)
        b = open(p, "rb").read() if exist else b""
        ds = sha(b)[:12]
        rs = str(r.get("sha256"))[:12]
        eq = "EQ" if exist and ds == rs else "DIFF"
        if eq == "DIFF":
            bad += 1
        lines = len(b.decode("utf-8", "replace").splitlines())
        cr = b.count(b"\r")
        print(f"{k:22s} {eq:4s} rec={rs} disk={ds} {len(b):>8}Б {lines:>5}стр CR={cr:<5} author={r.get('author')} at={str(r.get('recordedAt'))[:19]}")
    print("расхождений запись/диск:", bad)
    J = SB + "/docs/workflow/events.jsonl"
    jb = open(J, "rb").read()
    ls = jb.decode("utf-8", "replace").splitlines()
    print("журнал:", len(ls), "стр /", len(jb), "Б / sha", sha(jb)[:12],
          "| mtime", datetime.datetime.fromtimestamp(os.path.getmtime(J), datetime.timezone.utc).strftime("%H:%M:%S"))
    if "--journal" in sys.argv:
        n = int(sys.argv[sys.argv.index("--journal") + 1])
        for i in range(max(1, n - 3), min(len(ls), n + 3) + 1):
            d = json.loads(ls[i - 1])
            print("  стр", i, d.get("time"), d.get("event"), d.get("actor"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
