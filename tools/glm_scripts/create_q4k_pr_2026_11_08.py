"""Создать PR в Niko1221/Strata из форка: ветка q4k-down-experts-upstream → main."""
from __future__ import annotations

import json
import subprocess
import urllib.error
import urllib.request

TITLE = "q36: instantiate the grouped down-expert kernel for Q4_K (fmt 12)"
BODY = """## What this changes

`STRATA_D_FMTS` is the list of down-expert types that get a grouped kernel instance. Q4_K (fmt 12)
was absent from both of its branches, so models whose down experts are Q4_K could not load: `d_qk(12)`
returned 0, `native_expert_supported` refused the model, and a type 12 that reached `STRATA_DOWN`
would have hit `exit(1)` with a hint about `-DSTRATA_Q6K_EXPERTS=ON` — a hint that cannot work,
because the Q6K branch lacks 12 as well.

Two hunks:
* `src/kernels/cuda/iq_kernels.cu` — add `X(12)` to `STRATA_D_FMTS` in both branches;
* `src/kernels/native_grouped_parity.cpp` — add 12 to the (gate/up, down) pair list, so the parity
  gate exercises the new instantiation instead of only compiling it.

`Fmt<12>`, `is_iq(12)` and `iq_row_bytes` already existed, so no other site needs a new case — only
the instantiation was missing.

## Why it matters beyond one model

Qwen3.6-35B-A3B-heretic-Q4_K_M is packed mixed: 160 gate/up expert tensors in Q4_K and 80 down
tensors split evenly between Q4_K and Q6_K. The same shape occurs in other Q4_K_M conversions, so the
change opens the class, not just this file.

## Measurements (single RTX 3060 Ti, 8 GiB, CUDA 13.3)

Live points with this change, `master.txt` prompt, n=256, MTP 0, FA all, super N=4, KV q4_0:

| window | pp | tg |
| ---: | ---: | ---: |
| 64k | 1386.5 | 16.8 |
| 80k | 1273.0 | 16.5 |
| 96k | 1215.6 | 16.0 |
| 128k | 1026.1 | 14.3 |
| 160k | 932.4 | 13.1 |
| 176k | 942.0 | 14.1 |
| 192k | 940.7 | 13.9 |

Against KAT IQ4_XS on the same profiles pp is −7.8…+1.5 %, tg within −1.3…+0.7 tok/s. Needle at 96k:
6 records, 0 errors, 4/6 full-phrase hits, 6/6 by the number.

## What is not verified

The bench build used `-DSTRATA_BUILD_TESTS=OFF`, so `native_grouped_parity` itself has not been run
for fmt 12. Running that gate in CI is the first thing to do; the live points and the needle are what
vouch for the kernel today.
"""


def token() -> str:
    p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, timeout=60)
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("токен не получен")


def main() -> int:
    tok = token()
    body = {"title": TITLE, "head": "bahooo22:q4k-down-experts-upstream", "base": "main",
            "body": BODY, "draft": False}
    req = urllib.request.Request("https://api.github.com/repos/Niko1221/Strata/pulls",
                                 data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {tok}",
                                          "Accept": "application/vnd.github+json",
                                          "Content-Type": "application/json",
                                          "User-Agent": "bahooo22-gpu-unlock"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
        print(f"PR создан: #{data['number']} {data['html_url']} draft={data['draft']}")
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code}: {e.read(600).decode('utf-8', 'replace')}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
