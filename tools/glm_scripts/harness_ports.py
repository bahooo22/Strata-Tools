"""Единый источник истины о GPU-портах для всех гейтов праздности.

Класс дефекта, из-за которого модуль появился: номера портов переписывали руками в трёх скриптах
(`finish_strata_2026-11-10.py`, `run_tail_chain_2026-11-10.py`, `ab_ud_profile_2026-11-10.py`), и
каждый новый профиль возникал в одном списке и отсутствовал в двух других. Пропущенный порт в
гейте — это не опечатка в комментарии, а два сервера на одной видеокарте: pp и tg обеих сторон
после такого не значат ничего, а вывод «оптимизация не дала эффекта» нельзя ни опубликовать, ни
опровергнуть.

Порядок портов берётся из `harness/config/*.json` — тех же файлов, которые читает движок прогонов,
— поэтому новый профиль попадает в гейт сам, без правки скриптов.
"""
from __future__ import annotations

import json
import pathlib
import socket

STRATA = pathlib.Path(r"C:\Projects\Strata-3060Ti")
CONFIG = STRATA / "harness" / "config"

# Две API-точки serve вне профилей.
BASE = {8081, 8095}
# Скретч A/B: варианты пишут конфиги в E:\tmp, а не в harness/config, и по одному только
# конфигу их сервер в гейте не виден — это показала живая проверка на 8121.
SCRATCH = set(range(8121, 8137))


def config_ports(config_dir: pathlib.Path = CONFIG) -> set[int]:
    """Порты из профилей; битый или нечитаемый профиль не должен ронять гейт."""
    ports = set()
    for path in sorted(config_dir.glob("*.json")):
        try:
            port = json.loads(path.read_text(encoding="utf-8")).get("port")
        except (json.JSONDecodeError, OSError):
            continue
        if isinstance(port, int):
            ports.add(port)
    return ports


def known_ports(config_dir: pathlib.Path = CONFIG) -> list[int]:
    return sorted(set(BASE) | set(SCRATCH) | config_ports(config_dir))


def probe(port: int, timeout: float = 0.3) -> bool:
    """True — порт отвечает, то есть занят."""
    with socket.socket() as s:
        s.settimeout(timeout)
        return s.connect_ex(("127.0.0.1", port)) == 0


def live(config_dir: pathlib.Path = CONFIG) -> list[int]:
    """Слушающие порты из заведомного множества. Пустой список = карта свободна."""
    return [p for p in known_ports(config_dir) if probe(p)]


if __name__ == "__main__":
    import sys
    # `--selftest` — мера для гейта мерок: проверяет ЦЕЛОСТНОСТЬ списка, а не занятость карты.
    # Без разделения гейт краснеет каждый раз, когда прогон идёт, и «красный гейт» перестаёт
    # что-либо значить (10.11: живой 8124 засчитали провалом меры).
    if "--selftest" in sys.argv:
        cfg = config_ports()
        problems = []
        if not cfg:
            problems.append(f"из {CONFIG} не прочитано ни одного профиля")
        for port in (8095, 8121, 8136):
            if port not in known_ports():
                problems.append(f"порт {port} пропал из наблюдения")
        live_now = live()
        print(f"портов: конфиги {len(cfg)}, всего {len(known_ports())}; "
              f"живых сейчас {live_now or 0} (занятость — не провал меры)")
        for p in problems:
            print(f"[ПРОВЕРКА] {p}")
        raise SystemExit(1 if problems else 0)
    ports = live()
    print(f"портов под наблюдением: {len(known_ports())}, живых: {ports or 0}")
    raise SystemExit(1 if ports else 0)
