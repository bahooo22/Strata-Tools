"""Разбор строк профиля q36 из лога движка.

    python parse_profile.py <лог> [<лог> ...]

Печатает по каждому прогону: total, attn, gdn, gdn_scan, moe и доли gdn_scan/gdn.
Строки профиля пишутся в stderr движка (harness/logs/strata-*.log).
"""
from __future__ import annotations

import re
import sys

NUM = r"([0-9]+(?:\.[0-9]+)?)"


def parse_line(line: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for key in ("total", "head", "quant", "attn", "gdn", "gdn_scan", "moe", "draft", "verify", "commit"):
        m = re.search(rf"\b{key}\s+{NUM}\s*ms", line)
        if m:
            out[key] = float(m.group(1))
    return out


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    for path in sys.argv[1:]:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if not line.startswith("profile:"):
                    continue
                p = parse_line(line)
                if not p:
                    continue
                gdn = p.get("gdn", 0.0)
                scan = p.get("gdn_scan")
                share = f"{100.0 * scan / gdn:.1f} %" if scan is not None and gdn else "—"
                print(
                    f"{path}: total {p.get('total', 0):.0f} ms, attn {p.get('attn', 0):.0f}, "
                    f"gdn {gdn:.0f}, gdn_scan {scan if scan is not None else '—'}, "
                    f"moe {p.get('moe', 0):.0f} | scan/gdn {share}"
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
