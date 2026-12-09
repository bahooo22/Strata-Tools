# -*- coding: utf-8 -*-
"""Пересъёмка «закрытия остатков» (четвёртая доставка) по LOG2MD-CONVERTER.

Секции: slots, quotes, readme_anchors, attribution, units, filecount, newermt,
sandboxes, registry. Только чтение; git вызывается с --no-optional-locks, чтобы
не трогать index общего дерева.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path("C:/Projects/Strata-3060Ti")
DOCS = ROOT / "docs"
REG = ROOT / "tmp" / "docs-workflow-sandbox" / "docs" / "workflow"
TASK = REG / "tasks" / "LOG2MD-CONVERTER"
GLM = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm")
SES = GLM / "2026-12-03_session"
WF = "C:/Projects/Strata-3060Ti/engine/tools/workflow/workflow.py"
START_FULL = datetime.datetime(2026, 12, 3, 1, 7, 27)


def sha12(path):
    h = hashlib.sha256()
    h.update(Path(path).read_bytes())
    return h.hexdigest()[:12]


def lines(path):
    return Path(path).read_text(encoding="utf-8", errors="replace").splitlines()


def git(*args):
    p = subprocess.run(["git", "--no-optional-locks", *args], cwd=str(DOCS),
                       capture_output=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "").splitlines(), (p.stderr or "").splitlines()


def slots():
    st = json.loads((REG / "state.json").read_text(encoding="utf-8"))
    arts = st["tasks"]["LOG2MD-CONVERTER"]["artifacts"]
    claim = {
        "FULL_RUN_REPORT": (22856, "70ac0f8f425e"),
        "DECISION_RECORD": (8229, "393e397abed7"),
        "INTEGRATION_REPORT": (6513, "368db75e8568"),
        "REVIEW_REPORT": (25853, "6530674a5b0d"),
    }
    out = {}
    for name, (bytes_claim, sha_claim) in claim.items():
        f = TASK / (name + ".md")
        rec = arts.get(name, {})
        b = f.stat().st_size
        s = sha12(f)
        out[name] = {
            "bytes": b, "lines": len(lines(f)), "sha": s,
            "author": rec.get("author"), "record_sha": str(rec.get("sha256", ""))[:12],
            "file_eq_record": str(rec.get("sha256", "")).startswith(s),
            "bytes_claim_eq": b == bytes_claim, "sha_claim_eq": s == sha_claim,
        }
    return out


def quotes():
    """Цитаты моего отчёта в её слотах: старый снимок sha против актуального."""
    out = {}
    for name in ("FULL_RUN_REPORT", "DECISION_RECORD", "INTEGRATION_REPORT"):
        txt = (TASK / (name + ".md")).read_text(encoding="utf-8", errors="replace")
        out[name] = {
            "old_sha_hits": txt.count("663048d87843"),
            "new_sha_hits": txt.count("6530674a5b0d"),
            "pin_hits": {p: txt.count(p) for p in ("c9db1c0", "3e50897", "a0334b3")},
        }
    return out


def git_bytes(*args):
    p = subprocess.run(["git", "--no-optional-locks", *args], cwd=str(DOCS), capture_output=True)
    return p.returncode, p.stdout, p.stderr


def readme_anchors():
    rc, out, err = git("diff", "--name-only", "3e50897", "a0334b3")
    res = {"changed_files": out, "diff_rc": rc}
    for rel in ("README.md", "README.en.md", "inbox/README.md"):
        rc2, blob, e2 = git_bytes("show", f"HEAD:{rel}")
        work = (DOCS / rel).read_bytes()
        wl = [i for i, l in enumerate(lines(DOCS / rel), 1) if "log_to_md" in l]
        res[rel] = {
            "show_rc": rc2,
            "worktree_eq_head": work == blob,
            "head_bytes": len(blob), "worktree_bytes": len(work),
            "head_cr": blob.count(b"\r"), "worktree_cr": work.count(b"\r"),
            "mentions": work.decode("utf-8", "replace").count("log_to_md"),
            "mention_line_numbers": wl,
        }
    return res


def attribution():
    flags = ("--plan", "--adopt", "inbox_autopilot", "parse-fallback")
    out = {}
    for name in ("FULL_RUN_REPORT", "DECISION_RECORD", "INTEGRATION_REPORT", "REVIEW_REPORT"):
        txt = (TASK / (name + ".md")).read_text(encoding="utf-8", errors="replace")
        out[name] = {f: txt.count(f) for f in flags}
    conv = (DOCS / "log_to_md.py").read_text(encoding="utf-8", errors="replace")
    declared = sorted(set(re.findall(r'add_argument\(\s*"([^"]+)"', conv)))
    out["converter_flags"] = declared
    out["converter_has_plan"] = "--plan" in declared
    out["converter_has_adopt"] = "--adopt" in declared
    autop = (DOCS / "inbox_autopilot.py").read_text(encoding="utf-8", errors="replace")
    out["autopilot_flags"] = sorted(set(re.findall(r'add_argument\(\s*"([^"]+)"', autop)))
    out["autopilot_fallback_line"] = [i for i, l in enumerate(autop.splitlines(), 1)
                                      if "FALLBACK_CHUNK_BYTES" in l]
    return out


def units():
    big_b, big_s = 134927416, 831.4
    full_b, full_s = 1098662770, 6498.0
    mib = 2 ** 20
    out = {
        "big_s_per_MiB": round(big_s / (big_b / mib), 4),
        "big_s_per_MB10p6": round(big_s / (big_b / 10 ** 6), 4),
        "full_s_per_MiB": round(full_s / (full_b / mib), 4),
        "full_s_per_MB10p6": round(full_s / (full_b / 10 ** 6), 4),
        "big_MiB": round(big_b / mib, 4), "full_MiB": round(full_b / mib, 4),
    }
    txt = (TASK / "FULL_RUN_REPORT.md").read_text(encoding="utf-8", errors="replace")
    out["printed_hits"] = {t: txt.count(t) for t in
                           ("6,4611", "6,2018", "6,16", "6,2 ", "128,6768", "1047,7665")}
    return out


def count_dir(d):
    d = Path(d)
    top = [p for p in d.iterdir() if p.is_file()]
    subs = [p for p in d.iterdir() if p.is_dir()]
    rec = [p for p in d.rglob("*") if p.is_file()]
    return {"top_files": len(top), "subdirs": len(subs), "recursive_files": len(rec),
            "subdir_names": sorted(p.name for p in subs)}


def filecount():
    out = {}
    for tag, rel in (("log2md", SES / "log2md"), ("log2md_g3", SES / "log2md-g3"),
                     ("log2md_third", SES / "log2md-third")):
        if Path(rel).exists():
            out[tag] = count_dir(rel)
    return out


def newermt(cut_local):
    cut = cut_local.timestamp()
    rows = []
    for dp, dn, fn in os.walk(str(DOCS)):
        dn[:] = [x for x in dn if x != ".git"]
        for f in fn:
            p = os.path.join(dp, f)
            try:
                t = os.path.getmtime(p)
            except OSError:
                continue
            if t > cut:
                rows.append((t, os.path.relpath(p, str(DOCS))))
    rows.sort()
    pc = [r for r in rows if ".pytest_cache" not in r[1]]
    return {"count_no_git": len(rows), "count_no_git_no_pytestcache": len(pc),
            "newest": datetime.datetime.fromtimestamp(rows[-1][0]).strftime("%H:%M:%S") if rows else None,
            "pytestcache_rows": [
                (datetime.datetime.fromtimestamp(t).strftime("%H:%M:%S"), p)
                for t, p in rows if ".pytest_cache" in p],
            "after_commit_rows": [
                (datetime.datetime.fromtimestamp(t).strftime("%H:%M:%S"), p)
                for t, p in rows if t >= datetime.datetime(2026, 12, 3, 3, 10).timestamp()]}


def sandboxes():
    out = {}
    for tag in ("log2md-dryrun", "log2md-one", "log2md-big"):
        d = ROOT / "tmp" / tag
        if not d.exists():
            out[tag] = {"missing": True}
            continue
        start = d.stat().st_mtime
        rows = []
        for p in d.rglob("*"):
            if not p.is_file():
                continue
            try:
                st = p.stat()
            except OSError:
                continue
            if st.st_mtime > START_FULL.timestamp():
                rows.append((st.st_mtime, os.path.relpath(str(p), str(d)), st.st_size,
                             st.st_nlink))
        rows.sort()
        out[tag] = {"files_total": sum(1 for p in d.rglob("*") if p.is_file()),
                    "newer_than_full_start": len(rows),
                    "rows": [(datetime.datetime.fromtimestamp(t).strftime("%m-%d %H:%M:%S"),
                              n, sz, nl) for t, n, sz, nl in rows[:8]],
                    "dir_mtime": datetime.datetime.fromtimestamp(start).strftime("%m-%d %H:%M:%S")}
    plan = SES / "log2md-g3" / "plan-full.txt"
    out["plan_full_carrier"] = {"bytes": plan.stat().st_size if plan.exists() else None,
                                "sha": sha12(plan) if plan.exists() else None,
                                "declared": 2750061}
    return out


def registry():
    ev = (REG / "events.jsonl").read_text(encoding="utf-8", errors="replace").splitlines()
    tail = []
    for l in ev[-8:]:
        try:
            d = json.loads(l)
        except json.JSONDecodeError:
            continue
        tail.append({"kinds": d.get("kind") or d.get("type"), "actor": str(d.get("actor"))[:8],
                     "note": str(d.get("note") or "")[:70]})
    rc, out, err = git("rev-parse", "HEAD")
    return {"events_lines": len(ev), "tail": tail,
            "canon_head": (out[0][:7] if out else None), "canon_head_rc": rc,
            "gate": json.loads((REG / "state.json").read_text(
                encoding="utf-8"))["tasks"]["LOG2MD-CONVERTER"]["gate"]}


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--json-out")
    args = ap.parse_args()
    data = {
        "run_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "python": sys.version.split()[0],
        "slots": slots(),
        "quotes": quotes(),
        "readme_anchors": readme_anchors(),
        "attribution": attribution(),
        "units": units(),
        "filecount": filecount(),
        "newermt": newermt(datetime.datetime(2026, 12, 3, 0, 0, 0)),
        "sandboxes": sandboxes(),
        "registry": registry(),
    }
    txt = json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True)
    if args.json_out:
        Path(args.json_out).write_text(txt + "\n", encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
