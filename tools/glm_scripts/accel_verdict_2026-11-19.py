import glob
import json
import sys

TAG = sys.argv[1] if len(sys.argv) > 1 else "accel-0216"
J = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-19_session/grid16-2026-11-19.jsonl"
rows = []
for p in glob.glob(J):
    for ln in open(p, encoding="utf-8"):
        ln = ln.strip()
        if not ln.startswith("{"):
            continue
        try:
            r = json.loads(ln)
        except Exception:
            continue
        if str(r.get("tag", "")).startswith(TAG) and r.get("pp"):
            rows.append((r["tag"], float(r["pp"]), float(r["tg"])))
ctrl = [x for x in rows if "-pin-" in x[0]]
new = [x for x in rows if x[0].endswith("-new")]
if not ctrl or not new:
    print("VERDICT INCOMPLETE", rows)
    sys.exit(1)
cp = sum(x[1] for x in ctrl) / len(ctrl)
ct = sum(x[2] for x in ctrl) / len(ctrl)
np_ = new[0][1]
nt = new[0][2]
ratio = np_ / cp
print(f"CONTROL pin pp {cp:.1f} tg {ct:.2f} (n={len(ctrl)}) | NEW pp {np_:.1f} tg {nt:.2f} | ratio {ratio:.3f}")
print("ACCEPTED" if ratio >= 0.90 else "REJECTED")
sys.exit(0 if ratio >= 0.90 else 1)
