#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Router analysis for a nemotron decode route log (STRATA_NEMOTRON_ROUTE_LOG).

Input: lines "layer ex ex ex ex ex ex", 23 MoE lines per decode step.
Output: frequency concentration (how many (layer, expert) pairs cover X% of calls),
and cache-policy simulations over the step sequence (LRU / LFU / static top).

Usage: python -X utf8 nemo_route_analyze.py ROUTE_LOG [capacity]
"""
import collections
import sys


def load(path):
    steps = []
    cur = {}
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            p = line.split()
            if not p:
                continue
            il = int(p[0])
            exs = [int(x) for x in p[1:]]
            if il in cur:          # a layer repeats in the same step block -> next step
                steps.append(cur)
                cur = {}
            cur[il] = exs
    if cur:
        steps.append(cur)
    return steps


def simulate(steps, layers, cap, policy):
    """policy: 'lru' | 'lfu' | 'static' (top-cap by overall frequency, oracle). Returns (hits, calls, per-step)."""
    if policy == "static":
        freq = collections.Counter((il, ex) for s in steps for il in layers for ex in s[il])
        top = set(k for k, _ in freq.most_common(cap))
        hits = calls = 0
        for s in steps:
            for il in layers:
                for ex in s[il]:
                    calls += 1
                    hits += (il, ex) in top
        return hits, calls, []
    cache = collections.OrderedDict()     # key -> count (LFU) or 1
    hits = calls = 0
    per_step = []
    for s in steps:
        sh = 0
        for il in layers:
            for ex in s[il]:
                key = (il, ex)
                calls += 1
                if key in cache:
                    hits += 1
                    sh += 1
                    if policy == "lfu":
                        cache[key] += 1
                    else:
                        cache.move_to_end(key)
                else:
                    if len(cache) >= cap:
                        if policy == "lfu":
                            victim = min(cache, key=lambda k: cache[k])
                        else:
                            victim = next(iter(cache))
                        del cache[victim]
                    cache[key] = 1
        per_step.append(sh)
    return hits, calls, per_step


def main():
    path = sys.argv[1]
    cap = int(sys.argv[2]) if len(sys.argv) > 2 else 787
    steps = load(path)
    layers = sorted(steps[0].keys())
    per_step = [sum(len(s[il]) for il in layers) for s in steps]
    calls = sum(per_step)
    print("steps=%d layers=%d calls/step=%s total calls=%d" % (len(steps), len(layers), per_step[:3], calls))

    freq = collections.Counter((il, ex) for s in steps for il in layers for ex in s[il])
    ranked = freq.most_common()
    print("unique (layer,expert) pairs used: %d of %d" % (len(freq), len(layers) * 128))
    acc = 0
    marks = {}
    for k, (_, c) in enumerate(ranked, 1):
        acc += c
        for pct in (50, 60, 70, 80, 90):
            if pct not in marks and acc >= calls * pct / 100.0:
                marks[pct] = k
    print("static top-K coverage: " + ", ".join("%d%%=%d" % (p, marks.get(p, -1)) for p in (50, 60, 70, 80, 90)))
    layer_calls = sorted((sum(len(s[il]) for s in steps), il) for il in layers)
    print("per-layer calls: min=%d max=%d; first layer top10: %s" %
          (layer_calls[0][0], layer_calls[-1][0], collections.Counter(
              ex for s in steps for ex in s[layers[0]]).most_common(10)))

    for pol in ("lru", "lfu", "static"):
        hits, total, psh = simulate(steps, layers, cap, pol)
        extra = ""
        if psh:
            extra = "  per-step: %s  steady(last10)=%.1f/%d" % (
                psh[:10], sum(psh[-10:]) / 10.0, per_step[0])
        print("%-7s cap=%d hit=%d/%d = %.1f%%%s" % (pol, cap, hits, total, 100.0 * hits / total, extra))
    for c2 in (1000, 1200):
        hits, total, _ = simulate(steps, layers, c2, "lru")
        print("lru     cap=%d hit=%d/%d = %.1f%%" % (c2, hits, total, 100.0 * hits / total))


if __name__ == "__main__":
    main()
