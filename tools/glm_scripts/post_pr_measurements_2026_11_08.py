"""Комментарий с таблицей «до/после» в PR #31850. Токен из git credential fill, не печатается."""
from __future__ import annotations

import json
import subprocess
import urllib.request

BODY = """Measurements behind this branch (single RTX 3060 Ti, 8 GiB, CUDA 13.3, sm_86).

**Stock upstream `3cf03257` vs this fork**, KAT-Coder-V2.5 IQ4_XS, same flags
(`-ngl 99 --n-cpu-moe 30 -ctk/-ctv q4_0 -fa on -b 2048 -ub 2048`), 256-token responses on both
sides (the stock points were re-shot at 256 because decode does not warm up on 64 tokens):

| window | stock pp | stock tg | fork pp | pp gain |
| ---: | ---: | ---: | ---: | ---: |
| 64k | 546.9 | 7.39 | 1050.5 | +92% |
| 96k | 489.4 | 6.54 | 987.3 | +102% |
| 128k | 477.4 | 6.78 | 890.8 | +87% |

**Strata**, same model: stock (`146df3c4`, fp32 KV, no FA) reaches only 32k at 109–125 tok/s;
this fork reaches 64k/96k/128k/160k at 1504.0 / 1308.9 / 1091.9 / 959.9 pp.

**Q4_K_M experts**: with `down` experts in Q4_K the Qwen3.6-35B-A3B heretic Q4_K_M ladder runs
from 64k to 192k (1386.5 / 1273.0 / 1215.6 / 1026.1 / 932.4 / 942.0 / 940.7 pp); before that the
engine refused the model outright.

**Checked and rejected**: `-ub` is not a variable at `-b 2048` (64k with `-ub 8192` gives 87.3 pp
against 92.0 with `-ub 2048`); HAGS gives no gain (pp 781.5 / 793.5 / 545.8, tg 15.5 / 16.4 / 17.0
for off / on / off-after — the pp spread is page-cache warm-up).

The full record with per-point sources, profiles and reproduce commands is
`docs/research/MEASUREMENTS_2026-11-08.md` in the Strata fork
(https://github.com/bahooo22/Strata/blob/pr-fa-mma/docs/research/MEASUREMENTS_2026-11-08.md).
Every number there names its log; windows that were never taken are marked as such.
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
    req = urllib.request.Request(
        "https://api.github.com/repos/ggml-org/llama.cpp/issues/31850/comments",
        data=json.dumps({"body": BODY}).encode(), method="POST",
        headers={"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json", "User-Agent": "bahooo22-gpu-unlock"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.load(r)
    print(f"комментарий создан: {data.get('html_url')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
