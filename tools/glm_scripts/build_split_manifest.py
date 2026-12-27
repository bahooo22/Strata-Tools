# build_split_manifest.py - machine-readable manifest of monolith splits
# "upstream monolith line -> our part file line" for upstream-merge work.
#
# Rebuilds the mapping from git history alone: for each split commit, takes
# the parent blob of the monolith and the .cuh parts added by the commit,
# maps every part segment onto the monolith with difflib.SequenceMatcher
# (autojunk=False). C-wave parts are pure in-place moves (one run covering
# the whole segment); B-wave parts were regrouped from several distant
# monolith chunks (several runs, "reordered": true).
#
# REANCHOR pass (v2): when REANCHOR commit is set, parts drifted from their
# split-time segment are re-mapped against the same monolith parent blob at
# the REANCHOR tree, so runs describe current coordinates; parts that lost
# >10% coverage keep the split-time record. Post-split additions with no
# monolith origin (origin=upstream) are attached via EXTRA_PARTS entries.
#
# Usage: python -X utf8 build_split_manifest.py <WORKTREE> <OUT_JSON> [OLD_MANIFEST]
import json
import subprocess
import sys
import hashlib
from datetime import datetime, timezone
from difflib import SequenceMatcher

REANCHOR = "e865a16fe"
UPSTREAM_REV = "715c2c3b1"   # upstream v0.2.40: second anchor for parts upstream rewrote after the split

# parts created after the original split (normalization 2026-12-19):
# no split-commit enumeration, coordinates resolved at REANCHOR.
# reanchor=True  -> map current blob onto the fork-point monolith (carve-outs);
# origin set     -> upstream-born file, no mono_span at all.
EXTRA_PARTS = [
    {"feature": "dense_tc", "monolith": "engine/src/kernels/cuda/dense_i8_tc.cu",
     "file": "engine/src/kernels/cuda/dense_tc/dense_i8_tc_r97_exact.cuh",
     "reanchor": True,
     "note": "2026-12-19 carve-out of dense_i8_tc_r97.cuh 1462..2374"},
    {"feature": "dense_tc", "monolith": "engine/src/kernels/cuda/dense_i8_tc.cu",
     "file": "engine/src/kernels/cuda/dense_tc/dense_i8_tc_kqp_exact.cuh",
     "origin": "upstream v0.2.34 (eb6613fa): KQP-exact Q6_K/Q8_0 LM-head family added to the "
               "entry dense_i8_tc.cu monolith; not part of the fork-point monolith, no mono_span"},
    {"feature": "dense_tc", "monolith": "engine/src/kernels/cuda/dense_i8_tc.cu",
     "file": "engine/src/kernels/cuda/dense_tc/dense_i8_tc_k256_cpasync.cuh",
     "origin": "upstream v0.2.40 (715c2c3b1): coalesced cp.async SMEM-staged K-256 INT8 TC kernel "
               "(Q4_K/Q5_K/IQ4_XS) carved out at the W13 merge (e865a16fe split); no mono_span"},
    {"feature": "dense_tc", "monolith": "engine/src/kernels/cuda/dense_i8_tc.cu",
     "file": "engine/src/kernels/cuda/dense_tc/dense_i8_tc_w8a8_row.cuh",
     "origin": "upstream v0.2.40 (715c2c3b1): row-scaled W8A8 dense trunk verify + Q8_0/Q6_K repack "
               "+ dense_i8_tc_w8a8_prepare (STRATA_PF_GEMM_W8A8); carved out of the W13 k256 part "
               "at normalization (e865a16fe); no mono_span"},
]

# per-part reanchored notes that must match the hand re-anchor of 2026-12-19
REANCHOR_NOTES = {
    "engine/src/kernels/cuda/dense_tc/dense_i8_tc_r97.cuh":
        "2026-12-19 layout normalization after upstream v0.2.34 merge",
}

ENTRIES = [
    {"feature": "dense_tc", "move": "32a217d89",
     "root": "engine/src/kernels/cuda/dense_i8_tc.cu",
     "dir": "dense_tc", "split": "9ceaa9c49"},
    {"feature": "mmvq", "move": "32a217d89",
     "root": "engine/src/kernels/cuda/native_mmvq.cu",
     "dir": "mmvq", "split": "3c95cad2c"},
    {"feature": "iq", "move": "32a217d89",
     "root": "engine/src/kernels/cuda/iq_kernels.cu",
     "dir": "iq", "split": "2e4bbfec0"},
    {"feature": "iq", "move": "32a217d89",
     "root": "engine/src/kernels/cuda/i8_expert.cuh",
     "dir": "iq", "split": "e6d91f51c"},
    {"feature": "gr", "move": "0dbb6ea1e",
     "root": "engine/src/kernels/cuda/fused_gr.cu",
     "dir": "gr", "split": "cb6c286d0"},
    {"feature": "qsa", "move": "03b8549fd",
     "root": "engine/src/kernels/cuda/qsa_select.cu",
     "dir": "qsa", "split": "98121bb6f"},
    {"feature": "qsa", "move": "03b8549fd",
     "root": "engine/src/kernels/cuda/qsa_prompt_attn.cu",
     "dir": "qsa", "split": "e831d1950"},
    {"feature": "qsa", "move": "03b8549fd",
     "root": "engine/src/kernels/cuda/qsa_decode_attn.cu",
     "dir": "qsa", "split": "a6166a269"},
    {"feature": "dflash2", "move": "10897a997",
     "root": "engine/src/kernels/cuda/verify_kernels.cu",
     "dir": "dflash2", "split": "c9f20699c"},
    {"feature": "dflash2", "move": "10897a997",
     "root": "engine/src/kernels/cuda/dflash2.cu",
     "dir": "dflash2", "split": "8487d7cce"},
    {"feature": "dflash2", "move": "10897a997",
     "root": "engine/src/kernels/cuda/tree_verify_kernels.cu",
     "dir": "dflash2", "split": "0e940423d"},
    {"feature": "bf16", "move": "8efebc67e",
     "root": "engine/src/kernels/cuda/native_bf16.cu",
     "dir": "bf16", "split": "bcc65aaaf"},
    {"feature": "sampler", "move": "020ed4b05",
     "root": "engine/src/kernels/cuda/sampler.cu",
     "dir": "sampler", "split": "334fd7391"},
    {"feature": "q4s", "move": "b019f5416",
     "root": "engine/src/kernels/cuda/q4s_expert.cu",
     "dir": "q4s", "split": "732a2c3f7"},
    {"feature": "s2", "move": "57814ce3f",
     "root": "engine/src/kernels/cuda/shared_expert.cu",
     "dir": "s2", "split": "b1ba0371c"},
    {"feature": "s2", "move": "57814ce3f",
     "root": "engine/src/kernels/cuda/s2_expert_grouped.cu",
     "dir": "s2", "split": "b083cf616"},
    {"feature": "loop", "move": "7b5faa3b7",
     "root": "engine/src/kernels/cuda/loop_adapter.cu",
     "dir": "loop", "split": "f666e6d42"},
    {"feature": "vhead", "move": "e2ce3a2b7",
     "root": "engine/src/kernels/cuda/vhead_bitplane.cu",
     "dir": "vhead", "split": "106030c30"},
    {"feature": "mla", "move": "7f9ef176d",
     "root": "engine/src/kernels/cuda/mla_latent_attn.cu",
     "dir": "mla", "split": "f44c1e370"},
]

MIN_RUN = 5          # equal blocks shorter than this are treated as noise
ANCHOR_MIN = 3       # re-anchor pass keeps 3-line tails (carve boundary braces)
HEADER_LINES = 4     # comment + blank + "#pragma once" + blank


def git(repo, *args):
    r = subprocess.run(["git"] + list(args), cwd=repo, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), r.stderr.decode("utf-8", "replace")))
    return r.stdout


def blob(repo, rev_path):
    return git(repo, "show", rev_path).decode("utf-8")


def blob_opt(repo, rev_path):
    try:
        return blob(repo, rev_path).splitlines()
    except RuntimeError:
        return None


def seg_sha(seg):
    return hashlib.sha256(("\n".join(seg) + "\n").encode("utf-8")).hexdigest()


def part_header_lines(part_lines):
    for i in range(min(8, len(part_lines))):
        if part_lines[i].strip() == "#pragma once":
            return i + 2   # the #pragma once line and the blank line after it
    raise RuntimeError("part header mismatch (no '#pragma once' in the first 8 lines): %r" % part_lines[:4])


def map_part(mono_lines, part_lines, min_run=MIN_RUN):
    hdr = part_header_lines(part_lines)
    seg = part_lines[hdr:]
    sm = SequenceMatcher(None, mono_lines, seg, autojunk=False)
    blocks = [o for o in sm.get_opcodes() if o[0] == "equal" and o[2] - o[1] >= min_run]
    runs = []
    for _, i1, i2, j1, j2 in blocks:
        runs.append({"part_lines": [j1 + 1 + hdr, j2 + hdr],
                     "mono_span": [i1 + 1, i2]})
    mapped = sum(r["part_lines"][1] - r["part_lines"][0] + 1 for r in runs)
    reordered = len(runs) > 1
    out_of_order = runs != sorted(runs, key=lambda r: (r["mono_span"][0], r["part_lines"][0]))
    return {
        "runs": runs,
        "header_lines": hdr,
        "mapped_lines": mapped,
        "segment_lines": len(seg),
        "reordered": reordered,
        "out_of_order": out_of_order,
        "segment_sha256": seg_sha(seg),
    }


def find_include(repo, rev, candidates, base):
    """First line of `#include "<base>"` across candidate blobs (entry first)."""
    pat = '#include "%s"' % base
    for path in candidates:
        try:
            lines = blob(repo, "%s:%s" % (rev, path)).splitlines()
        except RuntimeError:
            continue
        for i, l in enumerate(lines):
            if pat in l:
                return i + 1, path
    return None, None


def main():
    repo, out = sys.argv[1], sys.argv[2]
    old_path = sys.argv[3] if len(sys.argv) > 3 else None
    head = git(repo, "rev-parse", "--short", "HEAD").decode().strip()
    branch = git(repo, "rev-parse", "--abbrev-ref", "HEAD").decode().strip()

    features = {}
    total_parts = 0
    reanchored_n = 0
    for e in ENTRIES:
        split, d = e["split"], e["dir"]
        name = e["root"].rsplit("/", 1)[-1]
        mono_at = "engine/src/kernels/cuda/%s/%s" % (d, name)

        numstat = git(repo, "show", "--numstat", "--format=", "-M", split).decode("utf-8", "replace")
        added_cuh = sorted(f[2] for f in (l.split("\t") for l in numstat.splitlines())
                           if len(f) == 3 and f[0] != "-"
                           and f[2].startswith("engine/src/kernels/cuda/%s/" % d)
                           and f[2].endswith(".cuh")
                           and f[2] != mono_at)
        if not added_cuh:
            raise RuntimeError("split %s: no .cuh parts added under %s/" % (split, d))

        mono_lines = blob(repo, "%s^:%s" % (split, mono_at)).splitlines()
        entry_lines = blob(repo, "%s:%s" % (split, mono_at)).splitlines()

        parts = []
        for p in added_cuh:
            part_lines = blob(repo, "%s:%s" % (split, p)).splitlines()
            m = map_part(mono_lines, part_lines)
            base = p.rsplit("/", 1)[-1]
            inc = next((i + 1 for i, l in enumerate(entry_lines)
                        if ('#include "%s"' % base) in l), None)
            m.update({"file": p, "header_lines": m["header_lines"],
                      "include_line_in_entry": inc})
            parts.append(m)

        parts.sort(key=lambda x: (x["runs"][0]["mono_span"][0] if x["runs"] else 10**9, x["file"]))
        for p in parts:
            if p["mapped_lines"] < 0.9 * p["segment_lines"]:
                raise RuntimeError("part %s: mapped %d of %d segment lines" %
                                   (p["file"], p["mapped_lines"], p["segment_lines"]))

        up_lines = blob_opt(repo, "%s:%s" % (UPSTREAM_REV, e["root"]))
        reanchor_pass(repo, d, mono_at, mono_lines, parts, up_lines)
        extras = [x for x in EXTRA_PARTS if x["feature"] == d and x["monolith"] == e["root"]]
        if extras:
            parts.extend(extra_records(repo, mono_lines, extras))

        for p in parts:
            if p.get("reanchored"):
                reanchored_n += 1

        pure = all(len(p["runs"]) == 1 and p["mapped_lines"] == p["segment_lines"]
                   for p in parts if not p.get("reanchored") and not p.get("origin"))
        mapped_mono = sum(r["mono_span"][1] - r["mono_span"][0] + 1
                          for p in parts for r in p["runs"])

        feat = features.setdefault(d, {"move_commit": e["move"], "monoliths": []})
        if feat["move_commit"] != e["move"]:
            raise RuntimeError("conflicting move commits for %s" % d)
        feat["monoliths"].append({
            "upstream_path": e["root"],
            "entry_path": mono_at,
            "split_commit": split,
            "parent_line_count": len(mono_lines),
            "pure_move": pure,
            "monolith_lines_mapped": mapped_mono,
            "parts": parts,
        })
        total_parts += len(parts)
        print("%s %s: %d parts, mono %d lines, mapped %d, pure_move=%s" %
              (d, name, len(parts), len(mono_lines), mapped_mono, pure))

    manifest = {
        "format": "strata-split-manifest-v1",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "branch": branch,
        "head_commit": head,
        "line_ending_note": "spans and hashes are over LF-normalized lines (repo blobs)",
        "line_map": "for a run with part_lines [a,b] and mono_span [s,e]: upstream monolith line L in [s,e] maps to part file line a + (L - s); inverse: L = part_line - a + s. A monolith line outside every run of every part has no direct mapping - locate its content by searching the feature directory.",
        "reordered_note": "reordered=true means the part was regrouped from several monolith chunks (B-wave); such parts are not pure in-place moves and upstream hunks inside their gaps must be checked against all parts of the feature.",
        "scope": "split monoliths of engine/src/kernels/cuda only; files moved or added whole are not covered and merge as normal files",
        "reanchor_note": "parts with reanchored=<note> keep runs over the file state at %s (monolith spans still refer to the split-time fork-point blob); drifted parts that kept their split-time record are reported by verify_drift." % REANCHOR,
        "mono_ref_note": "parts with mono_ref set (upstream %s) have their runs/mono_span over that upstream monolith blob instead of the split-time fork-point blob: the upstream rewrote more than 10%% of them after the split." % UPSTREAM_REV,
        "features": [dict(name=k, **v) for k, v in sorted(features.items())],
    }
    if old_path:
        old = json.load(open(old_path, encoding="utf-8"))
        for key, val in old.items():
            if key not in manifest and key.startswith("normalization_"):
                manifest[key] = val
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    print("MANIFEST OK: %d features, %d monoliths, %d parts, %d reanchored -> %s" % (
        len(manifest["features"]),
        sum(len(f["monoliths"]) for f in manifest["features"]),
        total_parts, reanchored_n, out))


def reanchor_pass(repo, d, mono_at, mono_lines, parts, up_lines=None):
    """Re-map drifted parts and refresh include lines at the REANCHOR tree."""
    if not REANCHOR:
        return 0
    listing = git(repo, "ls-tree", "-r", "--name-only", REANCHOR,
                  "engine/src/kernels/cuda/%s/" % d).decode("utf-8").split()
    n = 0
    for p in parts:
        try:
            cur = blob(repo, "%s:%s" % (REANCHOR, p["file"])).splitlines()
        except RuntimeError:
            print("KEEP-GONE %s (absent at %s)" % (p["file"], REANCHOR))
            continue
        hdr = p["header_lines"]
        if seg_sha(cur[hdr:]) != p["segment_sha256"]:
            m = map_part(mono_lines, cur, ANCHOR_MIN)
            if m["mapped_lines"] >= 0.9 * m["segment_lines"]:
                p["runs"] = m["runs"]
                p["header_lines"] = m["header_lines"]
                p["mapped_lines"] = m["mapped_lines"]
                p["segment_lines"] = m["segment_lines"]
                p["segment_sha256"] = m["segment_sha256"]
                p["reanchored"] = REANCHOR_NOTES.get(
                    p["file"], "re-anchored at %s after post-split edits (manifest regeneration)" % REANCHOR)
                n += 1
            else:
                print("KEEP-LOWCOVER %s: mapped %d of %d at %s" %
                      (p["file"], m["mapped_lines"], m["segment_lines"], REANCHOR))
                if up_lines:
                    mu = map_part(up_lines, cur, ANCHOR_MIN)
                    if mu["mapped_lines"] >= 0.9 * mu["segment_lines"]:
                        p["runs"] = mu["runs"]
                        p["header_lines"] = mu["header_lines"]
                        p["mapped_lines"] = mu["mapped_lines"]
                        p["segment_lines"] = mu["segment_lines"]
                        p["segment_sha256"] = mu["segment_sha256"]
                        p["reanchored"] = ("re-anchored against the upstream v0.2.40 (%s) monolith after post-split "
                                           "edits (manifest regeneration)" % UPSTREAM_REV)
                        p["mono_ref"] = "upstream %s" % UPSTREAM_REV
                        n += 1
                    else:
                        print("KEEP-LOWCOVER-UP %s: mapped %d of %d vs upstream %s" %
                              (p["file"], mu["mapped_lines"], mu["segment_lines"], UPSTREAM_REV))
        inc, src = find_include(repo, REANCHOR, [mono_at] + listing,
                                p["file"].rsplit("/", 1)[-1])
        if inc is not None:
            p["include_line_in_entry"] = inc
            if src and src != mono_at:
                p["included_from"] = src
    return n


def extra_records(repo, mono_lines, extras):
    out = []
    for x in extras:
        base = x["file"].rsplit("/", 1)[-1]
        d = x["feature"]
        listing = git(repo, "ls-tree", "-r", "--name-only", REANCHOR,
                      "engine/src/kernels/cuda/%s/" % d).decode("utf-8").split()
        cur = blob(repo, "%s:%s" % (REANCHOR, x["file"])).splitlines()
        seg = cur[HEADER_LINES:]
        inc, src = find_include(repo, REANCHOR, listing, base)
        if "origin" in x:
            rec = {"file": x["file"], "header_lines": HEADER_LINES,
                   "include_line_in_entry": inc, "runs": [], "mapped_lines": 0,
                   "segment_lines": len(seg), "reordered": False, "out_of_order": False,
                   "segment_sha256": seg_sha(seg), "origin": x["origin"]}
        else:
            m = map_part(mono_lines, cur, ANCHOR_MIN)
            gap = any(b["mono_span"][0] > a["mono_span"][1] + 1 + ANCHOR_MIN
                      for a, b in zip(m["runs"], m["runs"][1:]))
            rec = {"file": x["file"], "header_lines": HEADER_LINES,
                   "include_line_in_entry": inc}
            if src:
                rec["included_from"] = src
            rec.update({"runs": m["runs"], "mapped_lines": m["mapped_lines"],
                        "segment_lines": m["segment_lines"],
                        "reordered": m["out_of_order"] or gap,
                        "out_of_order": m["out_of_order"],
                        "segment_sha256": m["segment_sha256"],
                        "reanchored": x["note"]})
        out.append(rec)
    out.sort(key=lambda r: (r["include_line_in_entry"] or 10**9))
    return out


if __name__ == "__main__":
    main()