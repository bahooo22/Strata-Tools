"""Ожидание окончания отсоединённой пары ssd-cw (замер 18.11, GPU не трогает).

Живость берётся НЕ своей реализацией, а импортом `processes()` из проверенного наблюдателя
`piece8b_watch_2026-11-18.py`. Первая версия этого ожидателя звала wmic сама, без
`encoding="utf-8"`, а wmic отвечает UTF-16 - ключи csv.DictReader превращались в мусор, и
ожидатель дважды вынес ложное «ни раннера, ни сервера нет» над живым прогоном.

Опрос лёгкий и потому безопасный во время съёмки: только снимок процессов и размеры носителей,
без чтения чужих логов и без полной меры по JSONL. Печатает одну строку на смену состояния.

Коды выхода: 0 - раннера нет (пара закончилась или умерла), 1 - не дождался по дедлайну,
2 - детекция не удалась BOTH путями, ждать нельзя.
"""
from __future__ import annotations

import importlib.util
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
TMP = pathlib.Path(r"E:\tmp")
SESSION = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-18_session")
RUNNER_MARK = "piece8_ssd_coldwarm"
SERVER_MARK = "llama-server.exe"
BENCH_MARK = "bench_dialog.py"
POLL_S = 60
DEADLINE_S = 5400
CARRIERS = [TMP / "ssd-cw-1.jsonl", TMP / "ssd-cw-2.jsonl",
            TMP / "ssd-cw-1.err.txt", TMP / "ssd-cw-2.err.txt",
            SESSION / "piece8-ssd-coldwarm.txt"]
OUT: list[str] = []

_spec = importlib.util.spec_from_file_location("pw", HERE / "piece8b_watch_2026-11-18.py")
watch = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(watch)


def say(line: str) -> None:
    OUT.append(line)
    print(line, flush=True)


def marks() -> tuple[int, int, int]:
    """(раннер, bench-нога, сервер) по строкам проверенной меры; -1 - детекция не удалась."""
    lines = watch.processes()
    if lines and lines[0].startswith("wmic и tasklist"):
        return -1, -1, -1
    runner = sum(1 for l in lines if RUNNER_MARK in l)
    bench = sum(1 for l in lines if BENCH_MARK in l)
    server = sum(1 for l in lines if SERVER_MARK in l)
    return runner, bench, server


def carrier_line() -> str:
    return " ".join(f"{p.name}={p.stat().st_size if p.is_file() else 'НЕТ'}" for p in CARRIERS)


def main() -> int:
    say(f"префлайт: носители - {carrier_line()}")
    runner, bench, server = marks()
    if "--probe" in sys.argv:
        say(f"проба детекции: раннер={runner} bench-нога={bench} llama-server={server}")
        for l in watch.processes()[:8]:
            say("  " + l[:150])
        return 0 if runner >= 0 else 2
    if runner < 0:
        say(f"ПРОВАЛ: {watch.processes()[0]} - ни одна детекция не состоялась")
        return 2
    say(f"состояние на старте ожидания: раннер={runner} bench-нога={bench} llama-server={server}")
    if runner == 0 and server == 0:
        say("раннера и сервера нет уже сейчас - пара закончилась до ожидания; разбираем носители")
        say("итоговые носители - " + carrier_line())
        return 0
    last = (runner, bench, server)
    t0 = time.time()
    while time.time() - t0 < DEADLINE_S:
        time.sleep(POLL_S)
        now = marks()
        if now[0] < 0:
            say(f"{(time.time() - t0) / 60.0:6.1f} мин: детекция не удалась, повтор на следующем шаге")
            continue
        if now != last:
            say(f"{(time.time() - t0) / 60.0:6.1f} мин: раннер={now[0]} bench-нога={now[1]} "
                f"llama-server={now[2]} | {carrier_line()}")
            last = now
        if now[0] == 0:
            say(f"{(time.time() - t0) / 60.0:6.1f} мин: раннер исчез; llama-server={now[2]} "
                f"(ненулевой - значит осиротевший сервер, его надо убивать отдельно)")
            say("итоговые носители - " + carrier_line())
            return 0
    say(f"не дождался за {DEADLINE_S / 60.0:.0f} мин; носители - {carrier_line()}")
    return 1


if __name__ == "__main__":
    code = main()
    (SESSION / "piece19-wait-pair.txt").write_text("\n".join(OUT) + "\n", encoding="utf-8")
    say("носитель: glm/2026-11-18_session/piece19-wait-pair.txt")
    sys.exit(code)
