#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Union-merger for workflow artifacts that conflict when a task branch is squash-merged.

docs/workflow/state.json holds one record per task id, so two finished tasks never touch the
same leaf: the conflict is purely adjacency.  docs/workflow/events.jsonl is append-only.
Both therefore merge as a set union, keeping our ordering for shared records.

Usage: python wf_stage_union.py <REPO_ROOT> <out|-> [OURS_REF] [THEIRS_REF]
Reads both artifacts at OURS_REF (default index stage :2) and THEIRS_REF (default :3) and prints
the merged document; refs such as HEAD and a task branch work once the paths are already added.
"""
import json
import subprocess
import sys

STATE = "docs/workflow/state.json"
EVENTS = "docs/workflow/events.jsonl"


def blob(root, stage, path):
    return subprocess.run(["git", "-C", root, "show", f"{stage}:{path}"],
                          capture_output=True, check=True).stdout.decode("utf-8")


def merge_state(ours, theirs):
    a, b = json.loads(ours), json.loads(theirs)
    ta, tb = a.get("tasks", {}), b.get("tasks", {})
    clash = [k for k in set(ta) & set(tb) if ta[k] != tb[k]]
    if clash:
        raise SystemExit(f"STATE CONFLICT: {len(clash)} shared task records differ: {clash[:5]}")
    if a.get("version") != b.get("version"):
        raise SystemExit(f"STATE VERSION MISMATCH: {a.get('version')} vs {b.get('version')}")
    merged = dict(a)
    merged["tasks"] = {**ta, **{k: tb[k] for k in tb if k not in ta}}
    # Key order and escaping must stay byte-identical to what workflow.py writes, otherwise the
    # squash shows a whole-file rewrite instead of the one appended task record.
    return json.dumps(merged, ensure_ascii=False, indent=2) + "\n", len(merged["tasks"])


def ts_of(line, index):
    try:
        rec = json.loads(line)
    except json.JSONDecodeError:
        return (1, "", index)
    for key in ("ts", "at", "time", "timestamp"):
        val = rec.get(key)
        if val is not None:
            return (0, str(val), index)
    return (1, "", index)


def merge_events(ours, theirs):
    seen, rows = set(), []
    for src in (ours, theirs):
        for line in src.splitlines():
            if not line.strip() or line in seen:
                continue
            seen.add(line)
            rows.append(line)
    ordered = sorted(rows, key=lambda l: ts_of(l, rows.index(l)))
    return "\n".join(ordered) + "\n", len(ordered)


def main():
    if len(sys.argv) not in (3, 5):
        raise SystemExit(__doc__)
    root, out = sys.argv[1], sys.argv[2]
    ours_ref = sys.argv[3] if len(sys.argv) == 5 else ":2"
    theirs_ref = sys.argv[4] if len(sys.argv) == 5 else ":3"
    state, n_tasks = merge_state(blob(root, ours_ref, STATE), blob(root, theirs_ref, STATE))
    events, n_events = merge_events(blob(root, ours_ref, EVENTS), blob(root, theirs_ref, EVENTS))
    if out == "-":
        sys.stdout.write(state)
        return
    for path, text in ((STATE, state), (EVENTS, events)):
        with open(f"{root}/{path}", "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    print(f"UNION OK tasks={n_tasks} events={n_events} -> {STATE}, {EVENTS}")


if __name__ == "__main__":
    main()
