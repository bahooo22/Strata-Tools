"""Есть ли в бинаре строка отказа пред-аллокационного гейза #5715.

    python -X utf8 kit5715_marker_probe_2026-11-12.py [файл ...]

Зачем: вывод «в бинаре нет этой проверки» должен различать «строки нет» и «я не сумела прочитать
файл». Здесь поиск по сырым байтам, размер входа печатается, а отсутствие находки сопровождается
контролем: та же процедура ищет заведомо присутствующую строку того же файла.
Коды: 0 сверка состоялась, 2 файл не читается.
"""
from __future__ import annotations

import pathlib
import sys

MARKERS = {
    "refusal_5715": b"does not fit on this graphics card",
    "control_context_line": b" GiB of VRAM free",
    "control_mtp": b"MTP block",
    "control_kv_f16": b"no fp16 cache",
}


def main(argv: list[str]) -> int:
    files = argv or [
        r"C:/Projects/Strata-3060Ti/dist/gpu-infer-kit/bin/strata-q36.exe",
        r"C:/Projects/Strata-3060Ti/dist/gpu-infer-kit-kitall/bin/strata-q36.exe",
    ]
    bad = 0
    for f in map(pathlib.Path, files):
        if not f.is_file():
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет файла %s" % f)
            return 2
        data = f.read_bytes()
        print("=== %s (%d Б) ===" % (f, len(data)))
        hits = {name: data.count(marker) for name, marker in MARKERS.items()}
        for name, n in hits.items():
            print("   %-22s %d" % (name, n))
        # Контроль: если не найден ни один заведомо присутствующий маркер, молчание по refusal ничего не значит.
        controls = [n for k, n in hits.items() if k.startswith("control") and n]
        if not controls:
            print("   ПРОВАЛ МЕРЫ: контроль не найден - вывод о refusal не доказан")
            bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
