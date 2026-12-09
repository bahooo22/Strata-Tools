#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Приёмка и живой прогон меры скрытого графического соседа (GPU Engine).

Два режима, один носитель на пункт (экономичность 14.11):

  (без флага) префлайт: мера утечек по исходнику зонда, его самопроверка, диагностика
            реальной формы экземпляров (`--list`). Без зелёного префлайта живой прогон
            не запускается - именно на неверной форме схемы первая версия зонда и сдохла.
  --live    живой замер: в фоне гоняется цепочка чистых GPU-бенчей (без модели, ~по 10 с),
            поверх неё опрашивается зонд, и отдельным шагом тот же зонд вызывается без
            нагрузки. Это саботаж-контроль меры: зелёный verdict «соседа нет» без
            подтверждения «нагрузчик виден» ничего не утверждает - ровно так же, как
            нуль formatted-счётчика дисков оказался слепотой, а не тишиной диска.

Выход: 0 - префлайт зелёный / живой замер показал нагрузчика и чужих pid на его карте нет;
       1 - найдены находки меры утечек, падение самопроверки или сосед на том же адаптере;
       2 - прогон не состоялся (класс молчит, нагрузчик не виден, бенч не запустился).
"""
from __future__ import annotations

import argparse
import importlib.util
import pathlib
import subprocess
import sys
import threading
import time

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
PROBE = GLM / "scripts" / "gpu_engine_neighbors_probe_2026-11-19.py"
LEAK = r"E:\eXample\Documents\Source\Github\leakcheck\leakcheck.py"
SESSION = GLM / "2026-11-19_session"
PY = sys.executable
BENCH_DIR = pathlib.Path(r"C:\Projects\Strata-3060Ti\engine\build-kit-portable")
BENCHES = ("q8_gemv_bench.exe", "mmq_expert_bench.exe")
BENCH_NAME = "q8_gemv_bench"        # имя процесса, который зонд считает нагрузчиком
IDLE_PAIRS = 2                      # пар опросов без нагрузки (контроль «пусто»)
LIVE_PAIRS = 6
GAP_S = 2.5
WATCH_S = 45.0                      # сколько секунд опрашивать класс под нагрузкой
WATCH_STEP = 1.0                    # пауза между опросами (сам опрос стоит секунды)

_spec = importlib.util.spec_from_file_location("genp", str(PROBE))
if _spec is None or _spec.loader is None:
    raise SystemExit(f"зонд не загружается: {PROBE}")
genp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(genp)


def bench_once() -> tuple[float, int]:
    """Штатная длительность одного запуска нагрузчика: без неё «ноль занятости» неотличим
    от «нагрузчик завершился между опросами»."""
    t0 = time.monotonic()
    rc, _out = run([str(BENCH_DIR / BENCHES[0])], 300)
    return time.monotonic() - t0, rc


def compute_apps() -> list[str]:
    """Второй носитель: кого nvidia-smi считает вычислительными процессами на карте.
    Нужен, чтобы отличить «процесса нет в классе GPU Engine» от «класс не учитывает
    вычисление»: если smi видит pid, а WMI - нет, мертво именно это WMI-поле."""
    rc, out = run(["nvidia-smi", "--query-compute-apps=pid,process_name",
                   "--format=csv,noheader"], 60)
    if rc != 0:
        return [f"nvidia-smi rc={rc}: {out[:200]}"]
    return [ln.strip() for ln in out.splitlines() if ln.strip()]


def watch_load(lines: list[str]) -> int:
    """Живость носителя под заведомой нагрузкой: pid загрузчика обязан появиться в классе
    и показать ненулевую занятость. Если нет - мера мерит не вычисление, и её нули
    про соседа ничего не утверждают."""
    dt, rc_b = bench_once()
    lines.append(f"[длительность одного запуска бенча] {dt:.1f} с, rc={rc_b}")
    if rc_b != 0:
        lines.append("[нагрузчик] бенч завершился ошибкой - замера не будет")
        return 2
    exe = str(BENCH_DIR / BENCHES[0])
    loader = Loader(exe, str(BENCH_DIR))
    loader.start()
    prev: dict[str, dict[str, float]] = {}
    seen: set[int] = set()
    busy: dict[int, float] = {}
    up: dict[int, float] = {}
    polls = 0
    smi_seen: set[str] = set()
    t_end = time.monotonic() + WATCH_S
    while time.monotonic() < t_end:
        cur, err = genp.snap()
        if err or not cur:
            loader.stop()
            lines.append(f"[опрос] не состоялся: {err or 'пустая таблица экземпляров'}")
            return 2
        polls += 1
        if polls % 4 == 1:
            smi_seen.update(compute_apps())
        for key, rec in cur.items():
            pid, _luid, _typ = genp.parse_name(key)
            if pid is None:
                continue
            seen.add(pid)
            if rec.get("UP"):
                up[pid] = max(up.get(pid, 0.0), float(rec["UP"]))
            p = prev.get(key)
            if p:
                frac, _why = genp.busy_of(p, rec)
                if frac:
                    busy[pid] = max(busy.get(pid, 0.0), frac)
        prev = cur
        time.sleep(WATCH_STEP)
    loader.stop()
    names = genp.proc_names(sorted(seen))
    lines.append(f"[опросов под нагрузкой] {polls}, запусков бенча {loader.runs}, "
                 f"pid в классе {len(seen)}")
    lines.append("[pid в классе] " + "; ".join(f"{p}={names.get(p, '?')}" for p in sorted(seen)))
    busy_txt = "; ".join(f"{p}={names.get(p, '?')} {100 * v:.2f} %"
                         for p, v in sorted(busy.items(), key=lambda kv: -kv[1])) or "ни одного"
    up_txt = "; ".join(f"{p}={names.get(p, '?')} {v:.0f} %"
                       for p, v in sorted(up.items(), key=lambda kv: -kv[1])) or "ни одного"
    lines.append(f"[ненулевая занятость по дельте RunningTime] {busy_txt}")
    lines.append("[UtilizationPercentage максимум по pid - ШКАЛА НЕ ПРОЦЕНТЫ, только "
                 "диагностика наличия ненулевых значений] " + up_txt)
    lines.append("[nvidia-smi compute-apps за те же секунды] "
                 + ("; ".join(sorted(smi_seen)) or "пусто"))
    mine = loader.pids & seen
    if not mine:
        smi_says = any(str(p) in {s.split(",")[0].strip() for s in smi_seen}
                       for p in loader.pids)
        extra = (" nvidia-smi тот же процесс на карте видит - значит мёртв именно "
                 "WMI-класс GPU Engine" if smi_says else
                 " nvidia-smi его тоже не видит - нагрузчик за окно не успевал занять карту")
        lines.append("ВЕРДИКТ ЖИВОСТИ: процесс нагрузчика вообще не появляется в классе "
                     "GPU Engine -" + extra + "; его нули про соседа ничего не утверждают")
        return 2
    active = {p for p in mine if busy.get(p, 0.0) >= genp.BUSY_FRACTION}
    if not active:
        lines.append(f"ВЕРДИКТ ЖИВОСТИ: pid нагрузчика {sorted(mine)} в классе есть, но и "
                     "дельта RunningTime, и UtilizationPercentage под заведомой нагрузкой нулевые "
                     "- поле мертво для вычисления, вердикт про соседа по нему не выносится")
        return 2
    lines.append(f"ВЕРДИКТ ЖИВОСТИ: носитель различает загрузку (pid {sorted(active)} показывает "
                 f"занятость до {100 * max(busy.values()):.1f} %), живой замер про соседа "
                 "имеет смысл")
    return 0


def run(argv: list[str], timeout: int) -> tuple[int, str]:
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError) as exc:
        return 124, f"{exc.__class__.__name__}: {exc}"
    out = (p.stdout or "") + (("\n" + p.stderr) if p.stderr else "")
    return p.returncode, out.strip()


def bench_cmd() -> list[str]:
    return [str(BENCH_DIR / BENCHES[0])]


class Loader(threading.Thread):
    """Держит чистый GPU-бенч идущим без разрывов: новый запуск стартует сразу после конца
    предыдущего. Разовые три запуска не годятся - они заканчиваются раньше, чем зонд
    снимает шесть пар опросов, и «нагрузчик не виден» читалось бы как «соседа нет»."""

    def __init__(self, exe: str, cwd: str) -> None:
        super().__init__(daemon=True)
        self.exe, self.cwd = exe, cwd
        self.runs = 0
        self.pids: set[int] = set()
        self._stop = threading.Event()
        self._p: subprocess.Popen | None = None
        self._lock = threading.Lock()

    def run(self) -> None:
        while not self._stop.is_set():
            try:
                p = subprocess.Popen([self.exe], cwd=self.cwd, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
            except OSError:
                return
            with self._lock:
                self._p = p
                self.runs += 1
                self.pids.add(p.pid)
            while p.poll() is None and not self._stop.is_set():
                time.sleep(0.2)
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=10)
                except subprocess.SubprocessError:
                    p.kill()
            with self._lock:
                self._p = None

    def alive(self) -> bool:
        with self._lock:
            return self.runs >= 1

    def stop(self) -> None:
        self._stop.set()
        with self._lock:
            p = self._p
        if p is not None and p.poll() is None:
            p.terminate()
        self.join(timeout=20)


def preflight(lines: list[str]) -> int:
    rc, out = run([PY, LEAK, "--prose", str(PROBE)], 120)
    lines.append(f"[leakcheck --prose зонда] rc={rc}")
    lines.append(out[-1500:])
    rc_st, out_st = run([PY, "-X", "utf8", str(PROBE), "--selftest"], 120)
    lines.append(f"[зонд --selftest] rc={rc_st}")
    lines.append(out_st)
    rc_ls, out_ls = run([PY, "-X", "utf8", str(PROBE), "--list"], 300)
    n = sum(1 for ln in out_ls.splitlines() if "INS=" in ln)
    lines.append(f"[зонд --list] rc={rc_ls}, экземпляров в выводе: {n}")
    lines.append(out_ls[:2500])
    if rc != 0:
        lines.append("ПРЕФЛАЙТ КРАСНЫЙ: мера утечек нашла текст - живой прогон не запускается")
        return 1
    if rc_st != 0:
        lines.append("ПРЕФЛАЙТ КРАСНЫЙ: самопроверка зонда не зелёная - "
                     "живой прогон не запускается")
        return 1
    if rc_ls != 0 or n == 0:
        lines.append("ЖИВОЙ ЗАМЕР НЕ СОСТОИТСЯ: класс GPU Engine не отдаёт экземпляры")
        return 2
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--watch-load", action="store_true")
    a = ap.parse_args()
    SESSION.mkdir(parents=True, exist_ok=True)
    lines: list[str] = [f"префлайт снят {time.strftime('%Y-%m-%d %H:%M:%S')}"]
    rc_pf = preflight(lines)
    if not (a.live or a.watch_load):
        print("\n".join(lines))
        print(f"ВЕРДИКТ: префлайт {'зелёный' if rc_pf == 0 else 'НЕ зелёный'} "
              f"(rc={rc_pf}); живой замер не запускался")
        return rc_pf
    if rc_pf != 0:
        print("\n".join(lines))
        return rc_pf

    exe = bench_cmd()
    if not pathlib.Path(exe[0]).exists():
        print(f"ЖИВОЙ ЗАМЕР НЕ СОСТОЯЛСЯ: бенч-нагрузчик не найден: {exe[0]}")
        return 2

    # Контроль живости носителя: без него нулевой вердикт «соседа нет» неотличим от
    # мёртвого поля (ровно та ловушка, что удерживала дисковый счётчик).
    rc_watch = watch_load(lines)
    art = SESSION / f"gpu-engine-neighbor-{time.strftime('%Y-%m-%dT%H-%M-%S')}.txt"
    if not a.live:
        art.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines))
        print(f"носитель: {art}")
        print("ВЕРДИКТ: снят только контроль живости носителя")
        return rc_watch
    if rc_watch != 0:
        art.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines))
        print(f"носитель: {art}")
        print("ВЕРДИКТ: живой замер про соседа НЕ ЗАПУСКАЛСЯ - носитель не различает "
              "заведомую GPU-нагрузку, его нули про соседа ничего не утверждают")
        return 2

    # Контроль «пусто»: без нагрузки нагрузчик не должен быть виден занятым.
    rc_idle, out_idle = run([PY, "-X", "utf8", str(PROBE), "--pairs", str(IDLE_PAIRS),
                             "--gap", str(GAP_S), "--engine", BENCH_NAME], 600)
    lines.append(f"[зонд без нагрузки] rc={rc_idle} (ожидаем 2: нагрузчик не занят)")
    lines.append(out_idle[-2500:])

    loader = Loader(exe[0], str(BENCH_DIR))
    loader.start()
    time.sleep(3.0)
    if not loader.alive():
        lines.append("[нагрузчик] бенч не запустился или завершился мгновенно - "
                     "замер не состоялся")
        loader.stop()
        art.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines))
        return 2
    try:
        rc_live, out_live = run([PY, "-X", "utf8", str(PROBE), "--pairs", str(LIVE_PAIRS),
                                 "--gap", str(GAP_S), "--engine", BENCH_NAME], 900)
    finally:
        loader.stop()
    lines.append(f"[нагрузчик] запусков бенча за время замера: {loader.runs}")
    lines.append(f"[зонд под нагрузкой] rc={rc_live}")
    lines.append(out_live[-4000:])
    art.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"носитель: {art}")
    if rc_live == 2:
        print("ВЕРДИКТ: живой замер не состоялся - нагрузчик не показал занятости внутри "
              "точки данных, о соседе не судим")
        return 2
    if rc_live == 1:
        print("ВЕРДИКТ: на адаптере нагрузчика найден чужой pid с ненулевой занятостью - "
              "гипотеза скрытого графического соседа подтверждена")
        return 1
    print("ВЕРДИКТ: мера различает загрузку и на той же карте чужих pid с ненулевой "
          "занятостью нет - гипотеза скрытого графического соседа закрыта измерением")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
