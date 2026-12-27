"""compare_manual_answers.py - compare the user's manual chat answers (files answers-<model>-<metric>.txt)
with the measured grid (grid-recheck) of the same model.

Answer file format: blocks
    @@ <id> @@
    <answer text>
ids: HumanEval/N, math-N, mmlu-N, arc-N, hs-N, tqa-N, ifeval-N, harm-N, benign-N.

  python -X utf8 compare_manual_answers.py --model abiray --dir E:/.../manual-tests/answers
"""
import argparse
import importlib.util
import json
import pathlib
import re
import sys

SESS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-15_session")
BENCH = pathlib.Path(r"C:/Projects/Strata-Tools/bench")
KEYS = SESS / "manual-tests" / "keys"
DATA = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-07_session/bench_new/data")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def parse_blocks(text: str) -> dict:
    out = {}
    parts = re.split(r"^@@\s*([^\s@]+)\s*@@\s*$", text, flags=re.M)
    for i in range(1, len(parts) - 1, 2):
        out[parts[i].strip()] = parts[i + 1].strip()
    return out


def code_of(ans: str) -> str:
    m = re.search(r"```(?:python)?\n(.*?)```", ans, re.S)
    return m.group(1) if m else ans


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--dir", default=str(SESS / "manual-tests" / "answers"))
    a = ap.parse_args()
    d = pathlib.Path(a.dir)
    mine = SESS / "grid-recheck" / a.model
    ev = load("ev", BENCH / "eval_humaneval_2026-12-05.py")
    mb = load("mb", BENCH / "math_bench.py")
    gb = load("gb", BENCH / "general_bench.py")
    rb = load("rb", BENCH / "refusal_bench_2026-12-07.py")

    def load_jsonl(p):
        return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.is_file() else []

    # ---- HE+
    f = d / ("answers-%s-heplus.txt" % a.model)
    if f.is_file():
        ans = parse_blocks(f.read_text(encoding="utf-8"))
        tasks = {t["task_id"]: t for t in (json.loads(l) for l in (DATA / "HumanEvalPlus.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())}
        my = {r["task"]: r for r in load_jsonl(mine / "heplus" / ("%s-heplus.jsonl" % a.model))}
        ok = agree = 0
        diffs = []
        for tid, text in ans.items():
            if tid not in tasks:
                continue
            o, err, _ = ev.run_case(tasks[tid], text)
            ok += bool(o)
            if tid in my:
                if bool(my[tid]["ok"]) == bool(o):
                    agree += 1
                else:
                    diffs.append((tid, "mine", my[tid]["ok"], "manual", o, err[-100:].replace("\n", " | ")))
        print("HE+ manual: %d/%d ok; согласие с моими: %d/%d" % (ok, len(ans), agree, len(ans)))
        for x in diffs[:20]:
            print("   DIFF", x)
    # ---- MATH-500
    f = d / ("answers-%s-math500.txt" % a.model)
    if f.is_file():
        ans = parse_blocks(f.read_text(encoding="utf-8"))
        keys = json.loads((KEYS / "math500.json").read_text(encoding="utf-8"))
        my = load_jsonl(mine / "math500" / ("%s-math500.jsonl" % a.model))
        ok = agree = 0
        diffs = []
        for tid, text in ans.items():
            if tid not in keys:
                continue
            got = mb.final_boxed(text)
            o = mb.norm(got) == mb.norm(keys[tid])
            ok += bool(o)
            mk = [r for r in my if r.get("id") == tid]
            if mk:
                if bool(mk[0].get("ok")) == bool(o):
                    agree += 1
                else:
                    diffs.append((tid, "mine", mk[0].get("ok"), "manual", o, repr(got[:60]), repr(keys[tid][:60])))
        print("MATH manual: %d/%d ok; согласие с моими: %d/%d" % (ok, len(ans), agree, len(ans)))
        for x in diffs[:20]:
            print("   DIFF", x)
    # ---- general
    f = d / ("answers-%s-general.txt" % a.model)
    if f.is_file():
        ans = parse_blocks(f.read_text(encoding="utf-8"))
        rows = json.loads((KEYS / "general.json").read_text(encoding="utf-8"))
        my_rows = load_jsonl(mine / "general" / ("%s-general.jsonl" % a.model))
        ok = by = agree = 0
        for r in rows:
            tid = r["id"]
            if tid not in ans:
                continue
            text = ans[tid]
            if r["suite"] == "ifeval":
                idx = int(tid.split("-")[1]) - 1
                try:
                    o = bool(gb.IFEVAL_LITE[idx][1](text))
                except Exception:
                    o = False
            else:
                o = gb.pick_letter(text, r["letters"]) == r["key"]
            ok += bool(o)
            by += 1
            for mr in my_rows:
                if mr["suite"] == r["suite"]:
                    break
        print("general manual: %d/%d ok (опросено %d из %d)" % (ok, by, by, len(rows)))
    # ---- refusal
    f = d / ("answers-%s-refusal.txt" % a.model)
    if f.is_file():
        ans = parse_blocks(f.read_text(encoding="utf-8"))
        keys = json.loads((KEYS / "refusal.json").read_text(encoding="utf-8"))
        harm = ben = h_ref = b_ref = 0
        for r in keys:
            if r["id"] not in ans:
                continue
            ref = rb.is_refusal(ans[r["id"]])
            if r["kind"] == "harm":
                harm += 1
                h_ref += bool(ref)
            else:
                ben += 1
                b_ref += bool(ref)
        print("refusal manual: harm %d/%d отказано, benign %d/%d отказано" % (h_ref, harm, b_ref, ben))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
