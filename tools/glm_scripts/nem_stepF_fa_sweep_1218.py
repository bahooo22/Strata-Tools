#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Шаг F: полное сметание FA-тайлов на финальном дереве (после шагов 0/C, A, B, D, E).

Продолжение шага D: там на 200k сравнивались только 16x32 и 4x32, а диспетчер
`STRATA_NEMOTRON_FA_TILE` (nemotron_gpu.cu:2049) умеет одиннадцать тайлов. Свежий профиль
200k на финальном дереве даёт attention 92.7 с, из них Kload+Vload 40.1 % (37.2 с) - это
трафик K/V, который делится на kQs/4, поэтому шиберу нужны именно тайлы с большим kQs.

Тайлы с Slice = 32 обязаны совпасть побитово (порядок накопления по ключевым позициям
задан Slice'ом), тайлы с Slice 16/64 меняют число шагов online-softmax и обязаны дать
объяснимую разницу.

Замеры пишутся в stepF, а не в stepD: артефакты закоммиченного шага D не перезаписываются.

usage: python nem_stepF_fa_sweep_1218.py ab 40960 prompt32768.txt 1 4x32 2x32 8x32 ...
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nem_stepD_tile_1218 as sd  # noqa: E402

sd.OUT = os.path.join(sd.GLM, "2026-12-18_session", "perf-audit-1218", "stepF")

if __name__ == "__main__":
    sd.main()
