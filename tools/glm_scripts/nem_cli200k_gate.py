#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CLI 200k гейт регресса: один прогон дефолтной руки через nem_stepD_tile_1218.run,
но summary и логи - в указанный каталог (чтобы не перезаписывать прежние stepD-артефакты).

usage: python -X utf8 nem_cli200k_gate.py <out_dir>
Печатает строку вида "td_r0 rc=0 wall=... PP=... TG=..." и пишет CLI200K-SUMMARY.txt.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nem_stepD_tile_1218 as sd  # noqa: E402

PROMPT = os.path.join(os.path.dirname(HERE), "2026-12-17_session", "nemotron", "prompt204800.txt")

if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    sd.OUT = out
    rc, wall, pp, tg, _f = sd.run("gate", {}, 245760, PROMPT, 24, os.path.join(out, "cli200k.log"))
    with open(os.path.join(out, "CLI200K-SUMMARY.txt"), "w", encoding="utf-8") as fh:
        fh.write("rc=%d wall=%.1f PP=%.1f TG=%.1f (decode median step=%.4f s)\n"
                 % (rc, wall, pp, tg, (1.0 / tg) if tg else 0.0))
    print("summary ->", os.path.join(out, "CLI200K-SUMMARY.txt"), flush=True)
    raise SystemExit(0 if rc == 0 else 1)