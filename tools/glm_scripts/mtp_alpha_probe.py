#!/usr/bin/env python3
"""MTP drafts 3-5: pull the accept-rate out of any engine log at hand, and compute what D would pay.

Two separate jobs, deliberately kept apart:

  * MEASURED - `MTP <D> drafts: <accepted> of <offered> accepted (<pct>%)` lines printed by
    strata-q36 (q36_engine.cu:4594, the greedy-generation branch at 4575-4597).  Absent lines are
    reported as "no data", never as 0: a run with --mtp 0 prints nothing, and an empty scan is not
    an accept rate of zero.
  * COMPUTED - the expected tokens per speculative round and the round-cost model, from
    Leviathan et al. (arXiv 2401.10938 / Chen et al. 2402.01528, speedup formula), with the draft
    cost c left as a parameter because c is machine-specific and NOT measured here.

Usage:
  python mtp_alpha_probe.py --scan <dir> [<dir> ...]
  python mtp_alpha_probe.py --calc [--alpha 0.5 0.6 0.7] [--c 0.05 0.1 0.2 0.3] [--dmax 7]
  python mtp_alpha_probe.py --selftest
Exit codes: 0 ok (data found, or --calc only), 3 no data in the scanned trees (distinct from 0 accepted),
2 bad arguments.
"""

import argparse
import os
import re
import sys

ACCEPT_RE = re.compile(r"MTP\s+(\d+)\s+drafts:\s+(\d+)\s+of\s+(\d+)\s+accepted")


def collect(root, limit_mb=40):
    """Logs and text under root; skip anything huge so a scan cannot eat the disk."""
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in (".git", "node_modules", "__pycache__")]
        for fn in filenames:
            if not fn.lower().endswith((".log", ".txt", ".md")):
                continue
            p = os.path.join(dirpath, fn)
            try:
                if os.path.getsize(p) > limit_mb * 1024 * 1024:
                    continue
            except OSError:
                continue
            out.append(p)
    return out


def scan(roots):
    files, rows, parse_errors = [], [], 0
    for root in roots:
        if os.path.isfile(root):
            paths = [root]
        elif os.path.isdir(root):
            paths = collect(root)
        else:
            print(f"scan: no such path: {root}", file=sys.stderr)
            return None, [], 0
        for p in paths:
            try:
                with open(p, "r", encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
            except OSError:
                continue
            hits = 0
            for m in ACCEPT_RE.finditer(text):
                d, acc, off = int(m.group(1)), int(m.group(2)), int(m.group(3))
                rows.append((p, d, acc, off))
                hits += 1
            if hits:
                files.append(p)
            if "drafts:" in text and not hits:
                parse_errors += 1   # a drafts line we did not recognize: say so rather than stay silent
    return files, rows, parse_errors


def tokens_per_round(alpha, d):
    """Expected accepted tokens in a round of D drafts + 1 verified row (geometric, cap at D)."""
    if alpha <= 0.0:
        return 1.0
    if alpha >= 1.0:
        return d + 1.0
    return (1.0 - alpha ** (d + 1)) / (1.0 - alpha)


def speedup(alpha, d, c):
    """Round cost = D sequential draft forwards + 1 verify, in units of one greedy token step."""
    base = 1.0
    round_cost = d * c + 1.0
    return tokens_per_round(alpha, d) * base / round_cost


def fmt(v, nd=3):
    return f"{v:.{nd}f}"


def do_calc(alphas, cs, dmax):
    print("COMPUTED (model, not measurement): expected tokens per round / speedup vs greedy.")
    print("Round cost = D*c + 1, where c = (one MTP draft forward) / (one greedy token step), sequential drafts.")
    print()
    hdr = "alpha   c    " + " ".join(f"D={d:<2}" for d in range(1, dmax + 1))
    print(hdr)
    for alpha in alphas:
        for c in cs:
            cells = []
            for d in range(1, dmax + 1):
                cells.append(f"{fmt(speedup(alpha, d, c), 3):<4}")
            print(f"{fmt(alpha,2)}  {fmt(c,2)}  " + " ".join(cells))
        print(f"        tpr   " + " ".join(f"{fmt(tokens_per_round(alpha, d), 3):<4}" for d in range(1, dmax + 1)))
        best = max(range(1, dmax + 1), key=lambda d: speedup(alpha, d, cs[0]))
        print(f"        best D at c={fmt(cs[0],2)}: {best}")
        print()
    print("Break-even alpha per D and c (the alpha where speedup(D) first beats greedy):")
    hdr = "c    " + " ".join(f"D={d:<2}" for d in range(1, dmax + 1))
    print(hdr)
    for c in cs:
        cells = []
        for d in range(1, dmax + 1):
            lo, hi = 0.0, 1.0
            for _ in range(60):
                mid = (lo + hi) / 2
                if speedup(mid, d, c) >= 1.0:
                    hi = mid
                else:
                    lo = mid
            cells.append(f"{fmt(hi,3):<4}")
        print(f"{fmt(c,2)}  " + " ".join(cells))


def alpha_for_target(d, observed, c):
    """The alpha that makes speedup(D, c) equal the observed value (bisection; alpha is monotone)."""
    lo, hi = 0.0, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if speedup(mid, d, c) >= observed:
            hi = mid
        else:
            lo = mid
    return hi


def do_fit(d, observed, cs):
    """One measured speedup point does not identify alpha and c; it gives a curve.  Print alpha(c)."""
    print(f"FIT: one measured point - D={d}, decode speedup vs greedy = {observed}.")
    print("For each draft cost c, the alpha that would produce exactly this speedup (bisection on the model):")
    for c in cs:
        a = alpha_for_target(d, observed, c)
        print(f"  c={fmt(c,2)} -> alpha={fmt(a,3)}   (tpr={fmt(tokens_per_round(a, d),3)}, "
              f"best D at this c and alpha: "
              f"{max(range(1, 8), key=lambda k: speedup(a, k, c))})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan", nargs="+", default=[])
    ap.add_argument("--calc", action="store_true")
    ap.add_argument("--alpha", nargs="+", type=float, default=[0.40, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80])
    ap.add_argument("--c", nargs="+", type=float, default=[0.05, 0.10, 0.15, 0.20, 0.30])
    ap.add_argument("--dmax", type=int, default=7)
    ap.add_argument("--fit", metavar="D:SPEEDUP", default=None,
                    help="fit alpha(c) to one measured point, e.g. --fit 2:1.164")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        # 1: a known accept line, parsed to the right numbers.
        t = "strata-q36: prompt 96000 tokens in 8000.0 ms, 64 generated in 3500.0 ms (18.3 tok/s), MTP 2 drafts: 41 of 126 accepted (33%)\n"
        m = ACCEPT_RE.search(t)
        assert m and (int(m.group(1)), int(m.group(2)), int(m.group(3))) == (2, 41, 126), "selftest: parse"
        # 2: the model is checked against a hand-computed case: alpha=0.5, D=1 -> tpr = 1.5.
        assert abs(tokens_per_round(0.5, 1) - 1.5) < 1e-12, "selftest: tpr"
        # 3: D=2, alpha=0.5 -> tpr = 1.75; with c=0.25 the round costs 1.5 steps -> speedup 1.1666.
        assert abs(tokens_per_round(0.5, 2) - 1.75) < 1e-12, "selftest: tpr D=2"
        assert abs(speedup(0.5, 2, 0.25) - 1.75 / 1.5) < 1e-12, "selftest: speedup"
        # 4: alpha=0 is not "greedy speed" - the round still pays for the D drafts, so it is a loss of exactly 1/(D*c+1).
        assert abs(speedup(0.0, 3, 0.2) - 1.0 / 1.6) < 1e-12, "selftest: zero alpha is a loss"
        # 5: an accept line with offered=0 parses to offered=0, which the report prints as "no data", never as 0 %.
        m0 = ACCEPT_RE.search("MTP 3 drafts: 0 of 0 accepted (0%)")
        assert m0 and int(m0.group(2)) == 0 and int(m0.group(3)) == 0, "selftest: empty offered stays empty"
        # 6: the fitter inverts the model - given a speedup produced by alpha, it returns that alpha.
        target = speedup(0.55, 3, 0.10)
        assert abs(alpha_for_target(3, target, 0.10) - 0.55) < 1e-6, "selftest: fit"
        print("selftest: 6 checks ok")
        return 0

    rc = 0
    if a.scan:
        files, rows, parse_errors = scan(a.scan)
        if files is None:
            return 2
        if not rows:
            print(f"MEASURED: no accept data in {len(files)} scanned file(s) under {', '.join(a.scan)}")
            print("This is 'no data', NOT '0 %': a run with --mtp 0 prints no such line. "
                  "To get numbers, run the same prompt with --mtp 1..4 and read the 'MTP N drafts:' line.")
            rc = 3
        else:
            agg = {}
            for _p, d, acc, off in rows:
                k = agg.setdefault(d, [0, 0, 0])
                k[0] += acc
                k[1] += off
                k[2] += 1
            print(f"MEASURED: {len(rows)} accept line(s) in {len(set(r[0] for r in rows))} file(s).")
            for p in sorted(set(r[0] for r in rows)):
                print(f"  {p}")
            print("D  runs  accepted  offered  alpha(=accepted/offered)  tpr=expected tokens/round")
            for d in sorted(agg):
                acc, off, n = agg[d]
                alpha = (acc / off) if off else 0.0
                note = "" if off else "  (offered=0: no data, not 0 %)"
                print(f"{d}  {n:<5} {acc:<9} {off:<7} {fmt(alpha,3)}{note}"
                      f"                {fmt(tokens_per_round(alpha, d), 3)}")
        if parse_errors:
            print(f"note: {parse_errors} file(s) mention 'drafts:' in a form this parser does not recognize "
                  "(e.g. the serve-side 'suffix drafts' line, a different drafter).")
    if a.calc or (not a.scan and a.fit is None):
        do_calc(a.alpha, a.c, a.dmax)
    if a.fit is not None:
        try:
            d_s, sp_s = a.fit.split(":")
            do_fit(int(d_s), float(sp_s), a.c)
        except ValueError:
            print("bad --fit, expected D:SPEEDUP, e.g. --fit 2:1.164", file=sys.stderr)
            return 2
    return rc


if __name__ == "__main__":
    sys.exit(main())
