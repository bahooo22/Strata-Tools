#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Шаг J: руки поверх полосного префилла на 200k (только флаги окружения, без пересборки).

Основание: стена перешла из трафика в вычисления (K=14 медленнее K=8 при вдвое меньшем трафике). Стенд
`--bench-gpu` на форме экспертных gemm (up N=1856 K=2688, down N=2688 K=1856) даёт 14.50/16.18 TFLOP/s при
T=512, 16.08/19.60 при T=1024, 19.19/20.10 при T=2048, 20.13/20.14 при T=4096 - то есть боевой MoE-стейдж
(65.5 с, ~14.4 TF/s) упирается ровно в ядро на малом T, а не в обвязку. Здесь это проверяется косвенно:
дешёвые руки (тайл FA против attn-фазы 88.6 с, pinned mmap против 6.4 ГиБ/с стейджинга, глубина предвыборки)
снимаются без пересборки и показывают, сколько ещё дают не-ядерные рычаги.

usage: python nem_stepJ_band_ab_1218.py [arms..]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nem_stepD_tile_1218 as sd  # noqa: E402

GLM = sd.GLM
sd.OUT = os.path.join(GLM, "2026-12-18_session", "perf-audit-1218", "stepJ")
PROMPT = os.path.join(GLM, "2026-12-17_session", "nemotron", "prompt204800.txt")

B = "STRATA_NEMOTRON_BAND=8"
ARMS = [
    "b8@" + B,
    "b8_t12x64@" + B + ";STRATA_NEMOTRON_FA_TILE=12x64",
    "b8_t8x64@" + B + ";STRATA_NEMOTRON_FA_TILE=8x64",
    "b8_pin@" + B + ";STRATA_NEMOTRON_PIN_MMAP=1",
    "b8_pf16@" + B + ";STRATA_NEMOTRON_PREFETCH=16",
]

if __name__ == "__main__":
    os.makedirs(sd.OUT, exist_ok=True)
    sys.argv = [sys.argv[0], "ab", "245760", PROMPT, "1"] + (sys.argv[1:] or ARMS)
    sd.main()
