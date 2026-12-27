#!/usr/bin/env python
"""gen_prompt_ids_1217.py — файл prompt-ids (случайные id < vocab) для замеров скоростей Nemotron на Stratе.

python -X utf8 gen_prompt_ids_1217.py N [seed] > file
"""
import random
import sys

n = int(sys.argv[1])
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 7
rnd = random.Random(seed)
VOCAB = 131072
print(" ".join(str(rnd.randrange(0, VOCAB)) for _ in range(n)))
