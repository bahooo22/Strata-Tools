#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Re-split a W13 nemochonk/ncx/ncsy family of parts along statement boundaries (nemo_split_layout
scan) so every part file (header line included) is <=600 lines, without dropping blank lines.

    python -X utf8 w13_resplit_family.py <engine/src dir> <family>

family: engine | unit_test | ncx_main | ncsy_main
The family text = the parts' bodies (part header lines stripped) + the entry's code tail that sits
after the part includes (ncsy_main.cpp keeps 376 lines there). The text is re-cut with the
nemo_split_layout rules (part body <=599 lines, +1 header line = 600) and written back under the
same part names; new partNN names are added if the re-cut needs more. The entry keeps its header
line(s) before the includes and gets one #include per part.
"""
import importlib.util
import pathlib
import re

NSL = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/nemo_split_layout.py"
BODY_LIMIT = 599   # + 1 header line = 600

FAMILIES = {
    "engine": ("nemochonk/engine/engine.cu", "nemochonk/engine", "engine", "engine", 10),
    "unit_test": ("nemochonk/tests/unit_test.cpp", "nemochonk/tests", "unit_test", "tests", 5),
    "ncx_main": ("nemochonk/ncx/ncx_main.cu", "nemochonk/ncx", "ncx_main", "ncx", 10),
    "ncsy_main": ("nemochonk/sycl/ncsy/ncsy_main.cpp", "nemochonk/sycl/ncsy", "ncsy_main", "ncsy", 1),
}
HDR_RE = re.compile(r"^// (\w+): (\w+\.cuh) - part \d+ of the .* split\r?\n?$")


def load_nsl():
    spec = importlib.util.spec_from_file_location("nsl", NSL)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def cut(text, nsl, limit=BODY_LIMIT):
    lines = text.splitlines(keepends=True)
    can_after = nsl.scan(text)
    ppd = nsl.pp_depths(lines)
    nlines = len(lines)
    valid = [k for k in range(nlines) if can_after.get(k, False) and ppd[k + 1] == 0]
    follow_bad = ("else", "catch", "while", "finally")

    def ok_next(k):
        j = k + 1
        while j < nlines and not lines[j].strip():
            j += 1
        if j >= nlines:
            return True
        t = lines[j].lstrip()
        if t.startswith("}") or t.startswith("),"):
            return False
        for w in follow_bad:
            if t.startswith(w) and (len(t) == len(w) or not (t[len(w)].isalnum() or t[len(w)] == "_")):
                return False
        return True

    valid = [k for k in valid if ok_next(k)]
    valid_set = set(valid)
    cuts = []
    start = 0
    while nlines - start > limit:
        hi = min(start + limit - 1, nlines - 1)
        cands = [k for k in range(start, hi + 1) if k in valid_set and k >= start + 20]
        if not cands:
            raise SystemExit("no valid cut between lines %d and %d" % (start + 1, hi + 1))
        k = cands[-1]
        cuts.append(k)
        start = k + 1
    ranges = []
    pos = 0
    for k in cuts:
        ranges.append((pos, k))
        pos = k + 1
    ranges.append((pos, nlines - 1))
    return [lines[a:b + 1] for a, b in ranges]


def main():
    import sys
    root = pathlib.Path(sys.argv[1])
    fam = sys.argv[2]
    entry_rel, dir_rel, prefix, feat, nparts_old = FAMILIES[fam]
    nsl = load_nsl()
    entry = root / entry_rel
    d = root / dir_rel
    old_parts = [d / ("%s_part%02d.cuh" % (prefix, i + 1)) for i in range(nparts_old)]
    entry_lines = entry.read_bytes().decode("utf-8").splitlines(keepends=True)
    inc_re = re.compile(r'^#include "(%s_part\d+\.cuh)"\r?\n?$' % re.escape(prefix))
    first_inc = next(i for i, l in enumerate(entry_lines) if inc_re.match(l))
    last_inc = max(i for i, l in enumerate(entry_lines) if inc_re.match(l))
    prefix_hdr = entry_lines[:first_inc]
    tail = entry_lines[last_inc + 1:]
    eol = "\r\n" if entry_lines[0].endswith("\r\n") else "\n"
    body = []
    for p in old_parts:
        plines = p.read_bytes().decode("utf-8").splitlines(keepends=True)
        if not HDR_RE.match(plines[0]):
            raise SystemExit("%s: unexpected part header %r" % (p, plines[0][:80]))
        body.extend(plines[1:])
    text = "".join(body) + "".join(tail)
    new_parts = cut(text, nsl)
    while len(old_parts) < len(new_parts):
        old_parts.append(d / ("%s_part%02d.cuh" % (prefix, len(old_parts) + 1)))
    if len(new_parts) < nparts_old:
        for p in old_parts[len(new_parts):]:
            p.unlink()
        old_parts = old_parts[:len(new_parts)]
    for i, (p, pl) in enumerate(zip(old_parts, new_parts)):
        hdr = "// %s: %s - part %02d of the %s split%s" % (feat, p.name, i + 1, prefix, eol)
        p.write_bytes((hdr + "".join(pl)).encode("utf-8"))
    out = list(prefix_hdr)
    for p in old_parts:
        out.append('#include "%s"%s' % (p.name, eol))
    entry.write_bytes("".join(out).encode("utf-8"))
    recon = []
    for p in old_parts:
        pl = p.read_bytes().decode("utf-8").splitlines(keepends=True)
        recon.extend(pl[1:])
    ok = "".join(recon) == text
    print("%-10s: %d parts -> %d parts, sizes(with hdr) %s, text preserved=%s (tail %d lines, entry %d lines)" %
          (fam, nparts_old, len(new_parts), [len(x) + 1 for x in new_parts], ok, len(tail), len(out)))
    if not ok:
        raise SystemExit("text changed!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
