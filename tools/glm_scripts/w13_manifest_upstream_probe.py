#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Probe KEEP-LOWCOVER parts against the upstream v0.2.40 (715c2c3b1) monolith blobs.

    python -X utf8 w13_manifest_upstream_probe.py <worktree> <rebuild-log>
"""
import importlib.util
import json
import pathlib
import subprocess
import sys
from difflib import SequenceMatcher

BSM = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/build_split_manifest.py"
UPSTREAM = "715c2c3b1"


def blob(rev, path):
    r = subprocess.run(["git", "show", "%s:%s" % (rev, path)], capture_output=True)
    return r.stdout.decode("utf-8", "replace").splitlines() if r.returncode == 0 else None


def main():
    repo = pathlib.Path(sys.argv[1])
    spec = importlib.util.spec_from_file_location("bsm", BSM)
    bsm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bsm)
    man = json.loads((repo / "engine/src/kernels/cuda/MIGRATION-MANIFEST.json").read_text(encoding="utf-8"))
    log = pathlib.Path(sys.argv[2]).read_text(encoding="utf-8")
    kc = set(l.split()[1].split(":")[0] for l in log.splitlines() if l.startswith("KEEP-LOWCOVER "))
    res = []
    for f in man["features"]:
        for m in f["monoliths"]:
            ml = blob(UPSTREAM, m["upstream_path"])
            for p in m["parts"]:
                if p["file"] not in kc:
                    continue
                cur = (repo / p["file"]).read_text(encoding="utf-8").splitlines()
                h = bsm.part_header_lines(cur)
                seg = cur[h:]
                if not ml:
                    res.append((p["file"], 0, len(seg), 0))
                    continue
                sm = SequenceMatcher(None, ml, seg, autojunk=False)
                cov = sum(o[2] - o[1] for o in sm.get_opcodes()
                          if o[0] == "equal" and o[2] - o[1] >= bsm.ANCHOR_MIN)
                res.append((p["file"], cov, len(seg), len(ml)))
    res.sort(key=lambda x: x[1] / max(1, x[2]))
    ok = sum(1 for r in res if r[3] > 0 and r[1] >= 0.9 * r[2])
    print("KEEP parts", len(res), ">=90% vs upstream 0.2.40 mono:", ok)
    for r in res:
        print("%5.1f%% %-70s (%d/%d, mono %d)" % (100.0 * r[1] / max(1, r[2]), r[0].replace("engine/src/kernels/cuda/", ""), r[1], r[2], r[3]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
