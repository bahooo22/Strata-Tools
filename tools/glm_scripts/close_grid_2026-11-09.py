r"""Закрывающий прогон сетки 09.11: инвентарь по фактическим JSONL, затем только недостающие узлы.

    python close_grid_2026-11-09.py --plan                 # что снято, что осталось, оценка времени
    python close_grid_2026-11-09.py --run                  # дозакрыть всё недостающее
    python close_grid_2026-11-09.py --run --only strata    # фильтр по префиксу имени узла
    python close_grid_2026-11-09.py --run --max-min 120    # бюджет на очередь, сверх - не:start

Зачем отдельный скрипт: обе серии 09.11 оборвались на первой же точке. Исполнитель Страты зовёт
grid_run.py, а тот при первом же ненулевом rc возвращает код, и остальные окна серии не запускаются;
журнал при этом лежит в 2026-11-08_session, а сводка скрипта ищет его в сегодняшнем. Здесь узел -
одна точка: снятые окна пропускаются, оборванные повторяются, порядок от дешёвых к дорогим, отказ
одного узла не стоит очередь.

Единая точка истины по параметрам: константы и исполнители берутся импортом из прежних скриптов
(ud_iq3s_strata_2026-11-09.py, ud_iq3s_vs_hauhaucs_2026-11-09.py) и из harness/grid_run.py (длины
промпта по окнам), а не копированием, иначе профили и флаги разъедутся.

Мерка «снято»: живой pp/tg (у Страта - запись src с seconds, у llama - pp) или четыре позиции иглы
для узла игл. Строка rc без данных узлом не считается: это оборванный прогон, а не замер.
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import pathlib
import statistics
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve()
GLM = HERE.parent.parent
SCRIPTS = GLM / "scripts"
SESSION = GLM / f"{dt.date.today():%Y-%m-%d}_session"
# Узлы пишут в сегодняшний каталог, а снятое читается из всех съёмочных дней: после полуночи
# вчерашние журналы переставали быть видны, и уже закрытые узлы снова вставали в очередь.
PREV = GLM / "2026-11-08_session"
SESSIONS = sorted(GLM.glob("2026-11-*_session"))
TODAY = f"{dt.date.today():%Y-%m-%d}"


def load(path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(path.stem.replace("-", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


S = load(SCRIPTS / "ud_iq3s_strata_2026-11-09.py")      # Страта: профили, live_strata, иглы
L = load(SCRIPTS / "ud_iq3s_vs_hauhaucs_2026-11-09.py")  # llama: llama_grid, run_160k, needle_one
G = load(S.HARNESS / "scripts" / "grid_run.py")          # CHARS: символы master.txt по окнам

# Токенов в промпте по окнам - фактически из первичников 08.11 (prompt_tokens в grid-*.jsonl).
TOK = {"64k": 64660, "80k": 77378, "96k": 86589, "128k": 121808, "160k": 139293}
# 46.7 ток/с на 64k в Страте: 40 960 токенов за 877 с в оборванном прогоне UD
# (E:\tmp\strata-8105_server.log). Это оценка длины прогона, не замер pp.
UD_STRATA_TPS = 46.7
NEEDLE_NEED = L.RUNS * len(L.POSITIONS)  # 4 записи с position на узел игл

LOG = SESSION / f"close-grid-{TODAY}.log"
_fh = None


def say(msg: str) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    if _fh:
        _fh.write(line + "\n")
        _fh.flush()


def read_jsonl(path: pathlib.Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def grid_files(tag: str) -> list[pathlib.Path]:
    """Журналы сетки по всем съёмочным дням: grid_run писал в 08-сессию, узлы - в день прогона."""
    return [f for d in SESSIONS for f in sorted(d.glob(f"grid-{tag}-*.jsonl"))]


def strata_grid_done(slug: str, window: str) -> bool:
    tag = slug.replace("-", "")
    for f in grid_files(tag):
        for r in read_jsonl(f):
            if r.get("window") != window or r.get("cfg") != f"strata-{slug}-{window}":
                continue
            src = r.get("src", "")
            if not (isinstance(src, str) and src.startswith("{")):
                continue
            d = json.loads(src)
            if d.get("seconds"):
                return True
    return False


def llama_grid_done(family: str, window: str) -> bool:
    for d in SESSIONS:
        for f in sorted(d.glob(f"grid-{family}-*.jsonl")):
            for r in read_jsonl(f):
                if r.get("family") == family and r.get("window") == window and r.get("pp"):
                    return True
    return False


def needle_files(pattern: str) -> list[pathlib.Path]:
    """Файлы игл по всем съёмочным дням: дата в имени - это дата прогона, а не дата сводки."""
    return [f for d in SESSIONS for f in sorted(d.glob(pattern))]


def needle_rows(paths, key: dict) -> int:
    """Сколько записей с позицией снято для узла игл (vram-строки не считаются)."""
    n = 0
    for path in paths:
        for r in read_jsonl(path):
            if r.get("kind") == "vram" or not r.get("position"):
                continue
            if all(r.get(k) == v for k, v in key.items()):
                n += 1
    return n


def strata_needle_done(slug: str, window: str) -> bool:
    # В записях Страты нет поля window: узел задаёт только имя файла, и оно уникально (slug + окно + дата).
    # Ключ по несуществующему полю не совпадал никогда, и уже снятый узел вставал в очередь заново.
    return needle_rows(needle_files(f"needle-strata-{slug}-{window}-*.jsonl"), {}) >= NEEDLE_NEED


def llama_needle_done(model: str, window: str) -> bool:
    return needle_rows(needle_files("needle-ud-vs-hauhaucs-*.jsonl"),
                       {"model": model, "window": window}) >= NEEDLE_NEED


def prev_median_seconds(tag: str, window: str) -> float | None:
    """Длительность узла из первичников 08.11 той же модели - для оценки, не для замера."""
    vals = []
    for f in sorted(PREV.glob(f"grid-{tag}-*.jsonl")):
        for r in read_jsonl(f):
            if r.get("window") != window:
                continue
            src = r.get("src", "")
            if isinstance(src, str) and src.startswith("{"):
                s = json.loads(src).get("seconds")
                if s:
                    vals.append(float(s))
    return statistics.median(vals) if vals else None


def est_strata(slug: str, window: str) -> float:
    """Минуты на узел Страта-сетки: промпт на замеренной скорости плюс прогрев и старт сервера."""
    if slug == "ud-iq3s":
        return TOK[window] / UD_STRATA_TPS / 60 + 2
    med = prev_median_seconds("hereticq4km", window)
    return (med or TOK[window] / 450) / 60 + 2


def est_needle(engine: str, model: str, window: str) -> float:
    """Минуты на узел игл: NEEDLE_NEED заполнений окна до нужных токенов."""
    tokens = S.NEEDLE[window] if engine == "strata" else L.NEEDLE[window]
    if engine == "strata" and model == "ud-iq3s":
        per = tokens / UD_STRATA_TPS / 60
    elif engine == "strata":
        per = (prev_median_seconds("hereticq4km", window) or tokens / 450) / 60
    else:
        per = tokens / 1000 / 60
    return NEEDLE_NEED * per + 2


def build_tasks() -> list[dict]:
    """Очередь недостающих узлов, от дешёвых к дорогим: отказ дорогой линии не крадёт дешёвые."""
    tasks: list[dict] = []
    for fam, model_key in (("hauhaucs-iq4xs-ref", "hauhaucs-iq4xs"), ("ud-iq3s", "ud-iq3s")):
        windows = [w for w in L.WINDOWS if not llama_grid_done(fam, w)]
        if windows:
            tasks.append({"name": f"llama-grid-{fam}", "need": windows,
                          "est": 3 * len([w for w in windows if w != "160k"]) + 4,
                          "kind": "llama_grid", "fam": fam, "model": model_key})
    for window in ("96k", "128k"):
        for model_key in ("ud-iq3s", "hauhaucs-iq4xs"):
            if not llama_needle_done(model_key, window):
                tasks.append({"name": f"llama-needle-{model_key}-{window}", "kind": "llama_needle",
                              "model": model_key, "window": window,
                              "est": est_needle("llama", model_key, window)})
    for slug in S.MODELS:
        for window in S.WINDOWS:
            if not strata_grid_done(slug, window):
                tasks.append({"name": f"strata-grid-{slug}-{window}", "kind": "strata_grid",
                              "slug": slug, "window": window, "est": est_strata(slug, window)})
        for window in ("96k", "128k"):
            if not strata_needle_done(slug, window):
                tasks.append({"name": f"strata-needle-{slug}-{window}", "kind": "strata_needle",
                              "slug": slug, "window": window, "est": est_needle("strata", slug, window)})
    return tasks


def port_free(port: int) -> bool | None:
    """Порт пуст. None - мерка не состоялась.

    Своя версия вместо позаимствованной: netstat на русской Windows печатает заголовки в OEM-
    кодировке, а прогон идёт под PYTHONUTF8=1. Без errors="replace" reader-поток падает на
    UnicodeDecodeError, stdout становится None, и проверка выбрасывает TypeError - 09.11 это
    уронило все 14 узлов очереди за ноль секунд. Искомое ":<порт> " - чистый ASCII, поэтому
    замена байт на U+FFFD на мерку не влияет.
    """
    try:
        out = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.stdout is None:
        return None
    return f":{port} " not in out.stdout


def gate(what: str, port: int, need: int) -> int:
    """0 - можно поднимать сервер: карта свободна и порт пуст. Иначе код причины отказа."""
    free = L.free_vram_mib()
    if free is None:
        say(f"[GATE] {what}: nvidia-smi не отчитался - проверка не состоялась")
        return 2
    if need and free < need:
        say(f"[GATE] {what}: свободно {free} МиБ, нужно {need} - карта занята, не поднимаем")
        return 3
    state = port_free(port)
    if state is None:
        say(f"[GATE] {what}: netstat не отчитался по порту {port} - проверка не состоялась")
        return 5
    if not state:
        say(f"[GATE] {what}: порт {port} занят - прогон будет не одиночным")
        return 4
    say(f"[GATE] {what}: свободно {free} МиБ, порт {port} пуст")
    return 0


def gate_strata(cfg_name: str) -> tuple[int, int]:
    """Гейт перед Страта-узлом: профиль, порт и свободная карта. Возвращает (rc, port)."""
    path = S.CONFIG / f"{cfg_name}.json"
    if not path.exists():
        say(f"[FAIL] нет профиля {cfg_name} - нужен --profiles в ud_iq3s_strata")
        return 1, 0
    cfg = json.loads(path.read_text(encoding="utf-8"))
    port = int(cfg["port"])
    return gate(cfg_name, port, int(cfg.get("min_free_vram_mib") or 0)), port


def run_strata_grid(task: dict) -> int:
    slug, window = task["slug"], task["window"]
    cfg_name = f"strata-{slug}-{window}"
    rc, port = gate_strata(cfg_name)
    if rc:
        return rc
    out = SESSION / f"grid-{slug.replace('-', '')}-{TODAY}.jsonl"
    cmd = [str(S.VENV_PY), str(S.LIVE), cfg_name, "2048", str(G.CHARS[window]), str(port)]
    say(" ".join(str(c) for c in cmd))
    proc = subprocess.run([str(c) for c in cmd], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=str(S.HARNESS))
    with out.open("a", encoding="utf-8") as fh:
        for line in (proc.stdout or "").splitlines():
            if line.strip():
                fh.write(json.dumps({"pass": 1, "window": window, "cfg": cfg_name,
                                     "src": line.strip()}, ensure_ascii=False) + "\n")
        fh.write(json.dumps({"pass": 1, "window": window, "cfg": cfg_name,
                             "rc": proc.returncode}, ensure_ascii=False) + "\n")
    for line in (proc.stdout or "").splitlines():
        say(f"  {line.strip()[:300]}")
    if proc.returncode:
        say(f"  stderr: {(proc.stderr or '')[-400:]}")
    return proc.returncode


def run_strata_needle(task: dict) -> int:
    slug, window = task["slug"], task["window"]
    cfg_name = f"strata-{slug}-{window}"
    rc, _ = gate_strata(cfg_name)
    if rc:
        return rc
    out = SESSION / f"needle-strata-{slug}-{window}-{TODAY}.jsonl"
    port = int(json.loads((S.CONFIG / f"{cfg_name}.json").read_text(encoding="utf-8"))["port"])
    cmd = [sys.executable, str(S.NEEDLE_RUN), "--cfg", cfg_name, "--tokens", str(S.NEEDLE[window]),
           "--port", str(port), "--positions", ",".join(L.POSITIONS), "--runs", str(L.RUNS),
           "--out", str(out)]
    say(" ".join(str(c) for c in cmd))
    return subprocess.run([str(c) for c in cmd]).returncode


def run_llama_grid(task: dict) -> int:
    rc = 0
    missing = [w for w in task["need"]]
    cheap = [w for w in missing if w != "160k"]
    if cheap:
        if gate(f"сетка llama {task['fam']} {','.join(cheap)}", L.PORT, L.MIN_FREE_MIB):
            return 1
        cmd = [sys.executable, str(L.LLAMA_GRID), "--family", task["fam"],
               "--model", L.MODELS[task["model"]], "--windows", ",".join(cheap), "--passes", "1",
               "--ncmoe", str(L.NCMOE), "--port", str(L.PORT)]
        say(" ".join(str(c) for c in cmd))
        rc |= subprocess.run(cmd).returncode
    if "160k" in missing:
        if gate(f"сетка llama {task['fam']} 160k", L.PORT, L.MIN_FREE_MIB):
            return rc | 1
        rc |= L.run_160k(task["model"])
    return rc


def run_llama_needle(task: dict) -> int:
    model, window = task["model"], task["window"]
    if gate(f"иглы llama {model} {window}", L.PORT, L.MIN_FREE_MIB):
        return 1
    out = SESSION / f"needle-ud-vs-hauhaucs-{TODAY}.jsonl"
    recs = L.needle_one(model, window, out)
    bad = [r for r in recs if r.get("error")]
    for r in bad:
        say(f"  отказ: {str(r.get('error'))[:200]}")
    return 1 if bad else 0


DISPATCH = {"strata_grid": run_strata_grid, "strata_needle": run_strata_needle,
            "llama_grid": run_llama_grid, "llama_needle": run_llama_needle}


def show_state(tasks: list[dict]) -> None:
    say("=== снято (по фактическим журналам) ===")
    for fam, key in (("hauhaucs-iq4xs-ref", "hauhaucs-iq4xs"), ("ud-iq3s", "ud-iq3s")):
        got = [w for w in L.WINDOWS if llama_grid_done(fam, w)]
        say(f"llama сетка {fam:>18}: {', '.join(got) or 'нет ни одной точки'}")
    for slug in S.MODELS:
        got = [w for w in S.WINDOWS if strata_grid_done(slug, w)]
        say(f"strata сетка {slug:>17}: {', '.join(got) or 'нет ни одной точки'}")
    for model in ("ud-iq3s", "hauhaucs-iq4xs"):
        got = [w for w in ("96k", "128k") if llama_needle_done(model, w)]
        say(f"llama иглы {model:>18}: {', '.join(got) or 'нет ни одного узла'}")
    for slug in S.MODELS:
        got = [w for w in ("96k", "128k") if strata_needle_done(slug, w)]
        say(f"strata иглы {slug:>19}: {', '.join(got) or 'нет ни одного узла'}")
    say(f"=== очередь недостающего: {len(tasks)} узлов, оценка "
        f"{sum(t['est'] for t in tasks):.0f} мин ===")
    for i, t in enumerate(tasks, 1):
        say(f"{i:>3}. {t['name']:<34} ~{t['est']:.0f} мин")


def selftest() -> int:
    """Контроль мерки портов: занятый порт обязан быть занят, соседний - свободен.

    Без этого гейт неотличим от молча всё разрешающего: 09.11 он врал ровно в обратную сторону
    (падал на кодировке и ронял всю очередь). Коды: 0 - мерка различает состояния, 1 - нет.
    """
    import http.server
    import threading

    port = 8099
    srv = http.server.HTTPServer(("127.0.0.1", port), http.server.BaseHTTPRequestHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    time.sleep(0.5)
    busy, near = port_free(port), port_free(port + 1)
    srv.shutdown()
    srv.server_close()
    say(f"[SELFTEST] port_free({port}) (слушаем) = {busy}, port_free({port + 1}) = {near}")
    if busy is None or near is None:
        say("[SELFTEST] FAIL: мерка не отчиталась - проверка не состоялась")
        return 1
    if busy or not near:
        say("[SELFTEST] FAIL: мерка путает занятый и свободный порт")
        return 1
    say("[SELFTEST] ok: занятый и свободный порт различимы, UnicodeDecodeError не повторяется")
    return 0


def main() -> int:
    global _fh
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true", help="только инвентарь и очередь")
    ap.add_argument("--run", action="store_true", help="дозакрыть недостающие узлы")
    ap.add_argument("--selftest", action="store_true", help="проверить, что гейт различает занятый порт")
    ap.add_argument("--only", default="", help="префиксы имён узлов через запятую")
    ap.add_argument("--max-min", type=float, default=0.0, help="бюджет минут на очередь, 0 - без лимита")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not (a.plan or a.run):
        a.plan = True
    SESSION.mkdir(parents=True, exist_ok=True)
    prefixes = tuple(p.strip() for p in a.only.split(",") if p.strip())
    tasks = build_tasks()
    if prefixes:
        tasks = [t for t in tasks if t["name"].startswith(prefixes)]
    if _fh is None and a.run:
        _fh = LOG.open("a", encoding="utf-8")
        say(f"=== закрывающий прогон сетки, журнал узла -> {SESSION.name}, бюджет "
            f"{'без лимита' if not a.max_min else f'{a.max_min:.0f} мин'} ===")
    show_state(tasks)
    if a.plan or not a.run:
        return 0
    spent = 0.0
    rc_all = 0
    for i, t in enumerate(tasks, 1):
        if a.max_min and spent + t["est"] > a.max_min:
            say(f"[STOP] узел {t['name']} (~{t['est']:.0f} мин) не влезает в бюджет {a.max_min:.0f} мин")
            break
        say(f"--- {i}/{len(tasks)} {t['name']} старт (накоплено {spent:.0f} мин из ~"
            f"{sum(x['est'] for x in tasks):.0f}) ---")
        t0 = time.time()
        try:
            rc = DISPATCH[t["kind"]](t)
        except Exception as exc:  # noqa: BLE001 - отказ узла не должен ронять всю очередь
            say(f"[FAIL] {t['name']}: {type(exc).__name__}: {exc}")
            rc = 1
        spent += (time.time() - t0) / 60
        rc_all |= 1 if rc else 0
        say(f"--- {t['name']} {'ok' if not rc else f'FAIL rc={rc}'} за {(time.time() - t0) / 60:.1f} мин ---")
    say("=== состояние после очереди ===")
    show_state(build_tasks())
    say(f"[done] rc={rc_all}; лог: {LOG}")
    return rc_all


if __name__ == "__main__":
    raise SystemExit(main())
