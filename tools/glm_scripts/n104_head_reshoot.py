"""N: пересъёмка состояния канона и реестра после коммита A `888c2ba` (EN-зеркало README).

A прислала пакет на `4f9c54d`, но в 03:50 сделала ещё один коммит и перезаписала
`INTEGRATION_REPORT`; мера снимает фактическое состояние, а не состояние на момент письма.
"""
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

DOCS = Path("C:/Projects/Strata-3060Ti/docs")
SANDBOX = Path("C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox")
WF = Path("C:/Projects/Strata-3060Ti/engine/tools/workflow/workflow.py")
TASK = SANDBOX / "docs" / "workflow" / "tasks" / "LOG2MD-CONVERTER"
GLM = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-03_session")
CODE = ["log_to_md.py", "tests/test_log_to_md.py", "build_manifest.py", "tag_migrate.py"]
PAIRS = [("3e50897", "a0334b3"), ("a0334b3", "4f9c54d"), ("4f9c54d", "888c2ba"),
         ("3e50897", "888c2ba"), ("c9db1c0", "a0334b3")]
CARRIERS = ["e2e-plan-summary.json", "e2e-plan-stdout.txt", "e2e-plan-stderr.txt",
            "ctrl-live-plan-stdout.txt", "why-imported.json", "e2e-verdict.md",
            "event-note-e2e.txt", "letter-to-N-92-portability.md", "msg-4f9c54d.txt",
            "msg-888c2ba.txt", "README.md.before-110-fix", "README.en.md.before-en-fix"]
CLAIM = {"INTEGRATION_REPORT.md": "6f2fda78afb5", "FULL_RUN_REPORT.md": "70ac0f8f425e",
         "DECISION_RECORD.md": "393e397abed7", "REVIEW_REPORT.md": "777b8c08cd3f"}


def git(*args):
    return subprocess.run(("git", "--no-optional-locks", "-C", str(DOCS)) + args,
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace").stdout


def sha(path):
    b = Path(path).read_bytes()
    return {"bytes": len(b), "lines": len(b.decode("utf-8", "replace").splitlines()),
            "sha": hashlib.sha256(b).hexdigest()[:12]}


def main():
    out = {"captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "head": git("rev-parse", "--short", "HEAD").strip(),
           "status_short": [l for l in git("status", "--short").splitlines() if l.strip()],
           "log": [l for l in git("log", "--oneline", "-6").splitlines()],
           "pairs_code": [], "readme_en": [], "slots": {}, "carriers": {},
           "gates": {}}
    for a, b in PAIRS:
        d = git("diff", "--numstat", a, b, "--", *CODE)
        files = [l.split("\t") for l in d.splitlines() if l.strip()]
        out["pairs_code"].append({"pair": f"{a}..{b}", "files": len(files),
                                  "rows": ["%s +%s -%s" % (f[2], f[0], f[1]) for f in files]})
    for h in ("4f9c54d", "888c2ba"):
        txt = git("show", f"{h}:README.md")
        en = git("show", f"{h}:README.en.md")
        out["readme_en"].append({
            "commit": h,
            "ru_you_line": next((i + 1 for i, l in enumerate(txt.splitlines())
                                 if "### **You**" in l), None),
            "en_you_line": next((i + 1 for i, l in enumerate(en.splitlines())
                                 if "### **You**" in l), None),
            "ru_mentions_replicas": "реплики человека" in txt,
            "en_mentions_replicas": "human replicas" in en.lower() or "replicas" in en.lower()})
    for name in list(CLAIM) + ["IMPL_PLAN.md", "DOC_IMPL.md", "PATCH.diff", "algorithm.json"]:
        p = TASK / name
        if p.exists():
            rec = sha(p)
            rec["claim"] = CLAIM.get(name)
            rec["match"] = (rec["claim"] == rec["sha"]) if rec["claim"] else None
            out["slots"][name] = rec
    for name in CARRIERS:
        p = GLM / "log2md-g3" / name
        out["carriers"][name] = sha(p) if p.exists() else "MISSING"
    ev = list((SANDBOX / "docs" / "workflow").rglob("events.jsonl"))
    out["gates"]["events"] = [{"path": str(p.relative_to(SANDBOX)), **sha(p)} for p in ev]
    for cmd in (["status", "--task", "LOG2MD-CONVERTER"], ["validate", "--task", "LOG2MD-CONVERTER"]):
        pr = subprocess.run((sys.executable, str(WF)) + tuple(cmd), cwd=str(SANDBOX),
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
        out["gates"][cmd[0]] = {"rc": pr.returncode,
                                "stdout": pr.stdout.strip()[:900],
                                "stderr": pr.stderr.strip()[:300]}
    dst = Path(__file__).resolve().parent.parent / "2026-12-03_session" / "log2md-fifth" / "n104-head-reshoot.json"
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1)[:6000])
    print("written", dst)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
