#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Шаг K: широкий батч префилла (STRATA_NEMOTRON_PBATCH) против 8192, PP/TG на 200k поверх полосы.

Основание - стенд `--bench-gpu` (stepJ_bench_*.log, 2026-12-18) на БОЕВОЙ форме экспертных gemm
(up N=1856 K=2688, down N=2688 K=1856): T=512 даёт 14.50/16.18 TFLOP/s, T=1024 - 16.08/19.60, T=2048 -
19.19/20.10, T=4096 - 20.13/20.14. Боевой MoE-стейдж на чанке 8192 - это ровно T=512 (8192 строк x 8
экспертов / 128 экспертов), то есть 65.5 с фазы идут из ядра на малом T, а не из обвязки: группировка
`(token, expert)` и число вызовов не меняют порядок редукции K (тайл BM=64 по T, K-цикл внутри блока).

Цена - VRAM рабочих буферов слоя: они линейны по batch_cap (d_xb/d_xnb fp32, d_gxq/d_gxq2/d_gff/d_ge по
pairs=batch_cap x 8), а batch_set пересчитывает бюджет expert-слотов из остатка свободной памяти, поэтому
слоты ужимаются сами. Полоса при этом сама подбирает число чанков: d_stream = K x batch_cap x 2688 fp32,
аллокация перебирает K, K/2, K/4.

Приёмка: границы чанка ДВИГАЮТСЯ (8192 -> 16384), поэтому бит-точность проверяется заново parity-харнесом
nem_logits_parity_1218.py на 32k; расчёт на том, что все редукции внутри токена не зависят от числа строк
в батче. TG проверяется обязательно: ужим слотов замедляет decode, и после префилла идёт resize_batch(64),
возвращающий бюджет.

usage: python nem_stepK_pbatch_1218.py [arms..]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nem_stepD_tile_1218 as sd  # noqa: E402

GLM = sd.GLM
sd.OUT = os.path.join(GLM, "2026-12-18_session", "perf-audit-1218", "stepK")
PROMPT = os.path.join(GLM, "2026-12-17_session", "nemotron", "prompt204800.txt")

B = "STRATA_NEMOTRON_BAND=8"
ARMS = [
    "b8@" + B,
    "pb16k@" + B + ";STRATA_NEMOTRON_PBATCH=16384",
    "pb24k@" + B + ";STRATA_NEMOTRON_PBATCH=24576",
    "pb32k@" + B + ";STRATA_NEMOTRON_PBATCH=32768",
]

if __name__ == "__main__":
    os.makedirs(sd.OUT, exist_ok=True)
    sys.argv = [sys.argv[0], "ab", "245760", PROMPT, "1"] + (sys.argv[1:] or ARMS)
    sd.main()
