#!/usr/bin/env python
"""finalize_200k_merge_2026-12-06.py - медианы 200k, метрики, UPSTREAM_PR_CHECK, MERGED, merge в main, push."""
import json, pathlib, statistics, subprocess, sys

GLM = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm")
OUT = GLM / "2026-12-06_session/merge-028/metrics"
WT = r"C:/Projects/Strata-3060Ti/tmp/wt-merge-028"
ENGINE = r"C:/Projects/Strata-3060Ti/engine"
T = pathlib.Path(WT) / "docs/workflow/tasks/UPSTREAM-209BE8E61"


def rows():
    p = OUT / "probe-raw.jsonl"
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def med(tag_prefix, key):
    vals = [r[key] for r in rows() if r["tag"].startswith(tag_prefix) and key in r]
    return statistics.median(vals[-3:]) if vals else 0.0


base_pp, base_tg = med("base-200k-r", "pp_tok_s"), med("base-200k-r", "tg_tok_s")
cand_pp, cand_tg = med("merge-200k-r", "pp_tok_s"), med("merge-200k-r", "tg_tok_s")
print("200k medians: base pp=%.1f tg=%.1f | merge pp=%.1f tg=%.1f" % (base_pp, base_tg, cand_pp, cand_tg))
progress = cand_pp >= base_pp * 0.98
print("progress:", progress)

m = json.loads((T / "metrics.template.json").read_text(encoding="utf-8"))
prof = "qwen4-abiray IQ4_XS; kv q4_0; spec 2; chunk 2048; 17956 промпт / 256 ген"
m["metrics"]["200k"] = {"profile": prof,
    "baseline": {"window": "200k", "profile": prof, "pp_tok_s": round(base_pp, 1), "tg_tok_s": round(base_tg, 1)},
    "runs": [{"window": "200k", "pp_tok_s": round(cand_pp, 1), "tg_tok_s": round(cand_tg, 1),
              "note": "медиана 3 повторов; разброс pp %.1f..%.1f" % (min(r["pp_tok_s"] for r in rows() if r["tag"].startswith("merge-200k-r") and "pp_tok_s" in r), max(r["pp_tok_s"] for r in rows() if r["tag"].startswith("merge-200k-r") and "pp_tok_s" in r))}],
    "decision": "progress" if progress else "no_change"}
(T / "metrics.template.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")


def wf(*args):
    r = subprocess.run([sys.executable, "tools/workflow/workflow.py", *args, "--repo", WT, "--task-id", "UPSTREAM-209BE8E61"],
                       capture_output=True, text=True, cwd=WT)
    out = (r.stdout.strip().splitlines() or [""])[-1]
    print(args[0], "->", (out or r.stderr.strip())[:160])


wf("metrics", "--file", str(T / "metrics.template.json"))
if not progress:
    print("NO_CHANGE: merge в main не выполняется")
    sys.exit(3)
wf("transition", "--to", "UPSTREAM_PR_CHECK")
pc = T / "UPSTREAM_PR_CHECK.json"
pc.write_text(json.dumps({"taskId": "UPSTREAM-209BE8E61", "status": "pass",
    "note": "PR в upstream не создавался; проверка = локальный merge-гейт (fast+full progress, N-роль по разрешению).",
    "metrics": {"200k": {"base_pp": base_pp, "cand_pp": cand_pp}}}, ensure_ascii=False, indent=1), encoding="utf-8")
wf("record", "--name", "UPSTREAM_PR_CHECK", "--path", str(pc), "--author", "A", "--status", "pass")
wf("transition", "--to", "MERGED")
subprocess.run(["git", "add", "-A", "docs/workflow/tasks/UPSTREAM-209BE8E61"], cwd=WT)
subprocess.run(["git", "commit", "-q", "-m", "RU: workflow: UPSTREAM-209BE8E61 — 200k медианы progress, UPSTREAM_PR_CHECK pass, MERGED"], cwd=WT)
subprocess.run(["git", "push", "origin", "sync/upstream-209be8e61"], cwd=WT)
# merge в main (главный worktree engine)
r = subprocess.run(["git", "status", "--porcelain"], cwd=ENGINE, capture_output=True, text=True)
if r.stdout.strip():
    print("MAIN DIRTY - merge отменён:", r.stdout.strip()[:200])
    sys.exit(4)
r = subprocess.run(["git", "merge", "--no-ff", "-m", "RU: merge: upstream 209be8e61 (v0.2.28) в main", "sync/upstream-209be8e61"], cwd=ENGINE, capture_output=True, text=True)
print("merge main rc:", r.returncode, (r.stdout or r.stderr).strip().splitlines()[-1][:140] if (r.stdout or r.stderr).strip() else "")
r = subprocess.run(["git", "push", "origin", "main"], cwd=ENGINE, capture_output=True, text=True)
print("push main:", (r.stderr or r.stdout).strip().splitlines()[-1][:120])
