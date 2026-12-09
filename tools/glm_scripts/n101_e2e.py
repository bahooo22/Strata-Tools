"""Пересъёмка пятой доставки A по #92: коммит 4f9c54d, слоты, энд-энд-носители, якоря README.

Мерка ничего не пишет в канон и в реестр: только читает git, файлы слотов и носители glm,
пересчитывает единицы и сверяет буквы отчётов с носителями.

Запуск: python n101_e2e.py [--json-out ФАЙЛ]
"""

import hashlib
import json
import pathlib
import re
import subprocess
import sys

DOCS = pathlib.Path("C:/Projects/Strata-3060Ti/docs")
SANDBOX = pathlib.Path("C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox")
SLOT = SANDBOX / "docs/workflow/tasks/LOG2MD-CONVERTER"
GLM = pathlib.Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-03_session/log2md-g3")
CODE = ["log_to_md.py", "tests/test_log_to_md.py", "build_manifest.py", "tag_migrate.py"]
CLAIM_SLOTS = {
    "INTEGRATION_REPORT.md": (None, "6f2fda78afb5"),
    "FULL_RUN_REPORT.md": (22856, "70ac0f8f425e"),
    "DECISION_RECORD.md": (8229, "393e397abed7"),
    "REVIEW_REPORT.md": (34747, "777b8c08cd3f"),
}
CLAIM_CARRIERS = {
    "e2e-plan-summary.json": "cca5ad4a4d26",
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def git(*args):
    p = subprocess.run(["git", "--no-optional-locks", *args], cwd=str(DOCS), capture_output=True)
    return p.returncode, p.stdout, p.stderr


def hex12(b):
    return sha(b)[:12]


def section_git():
    o = {}
    rc, out, _ = git("rev-parse", "--short", "HEAD")
    o["head"] = out.decode().strip()
    rc, out, _ = git("show", "--numstat", "--format=%H %ad %s", "--date=format:%H:%M:%S", "HEAD")
    o["head_commit"] = out.decode("utf-8", "replace").strip().splitlines()
    rc, out, _ = git("diff", "--numstat", "a0334b3", "4f9c54d")
    o["diff_a0334b3_4f9c54d"] = out.decode("utf-8", "replace").strip().splitlines()
    o["code_diff"] = {}
    for f in CODE:
        rc, out, err = git("diff", "c9db1c0", "HEAD", "--", f)
        o["code_diff"][f] = len(out)
    return o


def section_readme():
    o = {}
    rc, old, _ = git("show", "a0334b3:README.md")
    rc, new, _ = git("show", "HEAD:README.md")
    o["old_bytes"] = len(old)
    o["new_bytes"] = len(new)
    o["cr_new"] = new.count(b"\r")
    lines_old = old.decode("utf-8", "replace").splitlines()
    lines_new = new.decode("utf-8", "replace").splitlines()
    o["lines_old"] = len(lines_old)
    o["lines_new"] = len(lines_new)
    diff = [(i + 1, a, b) for i, (a, b) in enumerate(zip(lines_old, lines_new)) if a != b]
    o["changed_lines"] = [{"n": i, "old": a[:160], "new": b[:160]} for i, a, b in diff]
    o["marker_in_new_README"] = [i + 1 for i, l in enumerate(lines_new) if "**You**" in l]
    wt = (DOCS / "README.md").read_bytes()
    o["worktree_equals_head"] = wt == new
    src = (DOCS / "log_to_md.py").read_bytes().decode("utf-8", "replace").splitlines()
    o["marker_print_sites"] = [i + 1 for i, l in enumerate(src) if "**You**" in l]
    o["snippet_269_287"] = ["%d: %s" % (i, src[i - 1][:120]) for i in range(269, 288)]
    return o


def section_slots():
    o = {}
    for name, (sz, sh) in CLAIM_SLOTS.items():
        p = SLOT / name
        if not p.exists():
            o[name] = {"missing": True}
            continue
        b = p.read_bytes()
        o[name] = {"bytes": len(b), "sha12": hex12(b), "lines": len(b.decode("utf-8", "replace").splitlines()),
                   "size_claim_ok": (sz is None or sz == len(b)), "sha_claim_ok": hex12(b).startswith(sh[:12])}
    ev = (SANDBOX / "docs/workflow/events.jsonl").read_bytes().splitlines()
    o["events_lines"] = len(ev)
    tail = []
    for line in ev[-4:]:
        d = json.loads(line.decode("utf-8"))
        tail.append({"actor": d.get("actor"), "event": d.get("event"), "note": (d.get("note") or "")[:90]})
    o["events_tail"] = tail
    return o


def section_carriers():
    o = {}
    names = ["e2e_plan_probe.py", "e2e-plan-summary.json", "why-imported.json",
             "ctrl-live-plan-stdout.txt", "e2e-verdict.md", "msg-4f9c54d.txt",
             "INTEGRATION_REPORT.md.before-e2e"]
    for n in names:
        p = GLM / n
        if not p.exists():
            o[n] = {"missing": True}
            continue
        b = p.read_bytes()
        rec = {"bytes": len(b), "sha12": hex12(b), "lines": len(b.decode("utf-8", "replace").splitlines())}
        o[n] = rec
        if n in CLAIM_CARRIERS:
            rec["sha_claim_ok"] = hex12(b).startswith(CLAIM_CARRIERS[n])
    summ = GLM / "e2e-plan-summary.json"
    if summ.exists():
        try:
            d = json.loads(summ.read_text(encoding="utf-8"))
            o["summary_parsed"] = True
            o["summary_flat"] = {k: (v if not isinstance(v, (dict, list)) else json.dumps(v, ensure_ascii=False)[:220])
                                 for k, v in d.items()} if isinstance(d, dict) else str(d)[:400]
        except Exception as e:
            o["summary_parsed"] = False
            o["summary_error"] = "%s: %s" % (type(e).__name__, str(e)[:160])
    live = GLM / "ctrl-live-plan-stdout.txt"
    if live.exists():
        t = live.read_text(encoding="utf-8", errors="replace")
        o["live_segments_line"] = [l for l in t.splitlines() if "сегмент" in l][:3]
        o["live_fallback_lines"] = sum(1 for l in t.splitlines() if "fallback" in l)
        o["live_sections"] = sorted(set(re.findall(r"(harness|imported|issues|measurements|reports|research|scripts|upstream)", t)))
        o["live_conf_nonzero"] = len(re.findall(r"0\.\d*[1-9]", t))
    return o


def main(argv=None):
    import argparse
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--json-out")
    o = ap.parse_args(argv)
    out = {"git": section_git(), "readme": section_readme(), "slots": section_slots(),
           "carriers": section_carriers(), "python": sys.version.split()[0]}
    text = json.dumps(out, ensure_ascii=False, indent=1)
    if o.json_out:
        pathlib.Path(o.json_out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
