#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Тест device_room из scripts/moe-cache-tune.py на логе issue #31911.

Лог — дословный фрагмент из issue: две строки `using device` (main и draft), буферы до и после
второй строки. Ожидание после фикса: free 7348, used 2025.75 (только буферы после последней
строки free), room 4810.25. До фикса used 5144.29 и room 1691 — именно эту ошибку описал автор.

Запуск: python -X utf8 test_moe_cache_room_2026-11-11.py ПУТЬ/moe-cache-tune.py
Коды: 0 тест прошёл, 1 расхождение, 2 модуль не читается.
"""
from __future__ import annotations

import importlib.util
import pathlib
import sys

LOG = """\
using device ROCm0 (AMD Radeon RX 7900 XTX) - 11922 MiB free
  ROCm0 model buffer size =  1573.63 MiB
  ROCm0 KV buffer size =   680.00 MiB
  ROCm0 KV buffer size =   212.50 MiB
  ROCm0 compute buffer size =   652.41 MiB
  ROCm0 MoE cache size =  1401.55 MiB for 14429.25 MiB of host experts
using device ROCm0 (AMD Radeon RX 7900 XTX) - 7348 MiB free
  ROCm0 model buffer size =   425.34 MiB
  ROCm0 compute buffer size =   474.00 MiB
  ROCm0 compute buffer size =   474.00 MiB
  ROCm0 compute buffer size =   652.41 MiB
"""


def main(argv) -> int:
    path = pathlib.Path(argv[1] if len(argv) > 1 else
                        r"C:/Projects/Strata-3060Ti/llama-moecache/scripts/moe-cache-tune.py")
    if not path.is_file():
        print("ПРОВАЛ МЕРЫ: нет файла %s" % path)
        return 2
    spec = importlib.util.spec_from_file_location("moe_cache_tune", path)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except SystemExit as exc:                     # модуль не должен ничего запускать на импорте
        print("ПРОВАЛ: модуль завершился при импорте: %s" % exc)
        return 2
    host, dev, free, used = mod.device_room(LOG)
    room = int(free - used - 512)
    print("host %.2f, устройство %s, free %d, used %.2f, room %d" % (host, dev, free, used, room))
    ok = (abs(host - 14429.25) < 0.01 and dev == "ROCm0" and free == 7348
          and abs(used - 2025.75) < 0.01 and room == 4810)
    print("%s ожидание: free 7348, used 2025.75, room 4810; до фикса было used 5144.29, room 1691"
          % ("PASS" if ok else "FAIL"))
    # Контроль саботажа: без второй строки free буферы обязаны учитываться все — функция не
    # должна «чинить» лог, в котором загрузки черновика не было.
    single = LOG.split("using device ROCm0", 2)[0] + "using device ROCm0" + \
        LOG.split("using device ROCm0", 2)[1]
    _h, _d, free1, used1 = mod.device_room(single)
    ctrl = free1 == 11922 and abs(used1 - 3118.54) < 0.01
    print("%s контроль без второй загрузки: free %d, used %.2f (ждём 11922 и 3118.54)"
          % ("PASS" if ctrl else "FAIL", free1, used1))
    return 0 if (ok and ctrl) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
