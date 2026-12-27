#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Шаг H: тайл FA на 200k (флаги окружения, без пересборки).

Сметание шага F делалось на 32k и дало вердикт 4x32 (1287.3 против 1257.0 у 16x32). Переносить его на
200k нельзя: на 32k attention занимает 10.6 с из 26.9, а на 200k - 92.7 с из 223.3, то есть 41.5 % стены,
и доли фаз в ядре меняются местами. Свежий профиль финального дерева (LOG_prof.txt, 05:39) даёт внутри FA
постоянные доли Kload 21.3 % QK 26.6 % Vload 18.8 % softmax 13.6 % PV 19.7 %; Kload+Vload = 40.1 % = 37.2 с
это ровно тот трафик, который делится на kQs/4 согласно комментарию nemotron_fa.cuh:401 ("it is the memory
side, not the MMA, that binds"). На 32k выигрыш от этого деления съедается резидентностью KV в L2, на 200k
он обязан проявиться - там KV-префикс дорастает до 1.4 ГБ.

Руки: базовый 4x32 (тайл коммита D) против query-тяжёлых 16x32, 12x64, 8x64. Все Slice=32 покрываются
прежним паритетом логитов, Slice=64 требует объяснимой разницы, зафиксированной числом (правило приёмки
шага D), поэтому победителя проверяет паритет, а не только мера.

usage: python nem_stepH_fa200k_1218.py [tiles..]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nem_stepD_tile_1218 as sd  # noqa: E402

GLM = sd.GLM
sd.OUT = os.path.join(GLM, "2026-12-18_session", "perf-audit-1218", "stepH")
PROMPT = os.path.join(GLM, "2026-12-17_session", "nemotron", "prompt204800.txt")

TILES = ["4x32", "16x32", "12x64", "8x64"]

if __name__ == "__main__":
    os.makedirs(sd.OUT, exist_ok=True)
    sys.argv = [sys.argv[0], "ab", "245760", PROMPT, "1"] + (sys.argv[1:] or TILES)
    sd.main()
