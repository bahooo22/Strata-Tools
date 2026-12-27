"""recheck_humaneval.py - re-run the current eval_humaneval measure (clean/run_case) over the saved answers of
both models; prints old -> new pass counts and the flipped tasks.

  python -X utf8 recheck_humaneval.py
"""
import importlib.util
import json
import pathlib

EV = pathlib.Path(r"C:/Projects/Strata-Tools/bench/eval_humaneval_2026-12-05.py")
DATA = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-07_session/bench_new/data/HumanEvalPlus.jsonl")
SESS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-15_session")

spec = importlib.util.spec_from_file_location("ev", EV)
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)

tasks = {t["task_id"]: t for t in
         (json.loads(l) for l in DATA.read_text(encoding="utf-8").splitlines() if l.strip())}
out_dir = SESS / "recheck"
out_dir.mkdir(parents=True, exist_ok=True)

for sub, model in (("grid-abiray", "abiray"), ("grid-bartowski", "bartowski")):
    p = SESS / sub / "heplus" / ("%s-heplus.jsonl" % model)
    rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    old = sum(1 for r in rows if r.get("ok"))
    new_rows = []
    flips = []
    for r in rows:
        ok2, err2, code2 = ev.run_case(tasks[r["task"]], r["answer"])
        if ok2 != r.get("ok"):
            flips.append((r["task"], r.get("ok"), ok2, (err2 or "")[-120:].replace("\n", " | ")))
        r2 = dict(r)
        r2["ok"] = ok2
        r2["err"] = err2 if not ok2 else ""
        r2["code"] = code2
        new_rows.append(r2)
    new = sum(1 for r in new_rows if r["ok"])
    (out_dir / ("%s-heplus-recheck.jsonl" % model)).write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in new_rows) + "\n", encoding="utf-8")
    print("%s HE+ old %d -> new %d (flips %d)" % (model, old, new, len(flips)))
    for t, o, n, e in flips:
        print("   %-16s %s -> %s  %s" % (t, o, n, e))
