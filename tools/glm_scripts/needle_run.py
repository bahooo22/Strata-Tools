"""Исполнитель needle-плана: поднимает сервер по конфигу harness и задаёт иглу в start/mid/end.

    python needle_run.py --cfg strata-kat-iq4xs-96k-cwh --tokens 78000 --port 8083 \
        --out E:/tmp/needle-c-96k.jsonl [--env STRATA_KV_WH=1]

Отличие от needle_128k.py: тот строит план и считает совпадения, но не поднимает движок.
Здесь промпт собирается теми же функциями build/make_code/score, сервер поднимается из
конфига (как live_strata.py), ответы пишутся JSONL. Качество, не скорость.

Два гейта появились 08.11 после того, как игла на heretic Q4_K_M (#268) шесть раз подряд
дала промах: GET /health отвечает 200 и с "loaded": false (serve/server.py:8131-8135), а при
lazy_load движок поднимается только на первом запросе — игла в 86589 токенов уходила в
незагруженный сервер на занятой карте и ловила 503. Поэтому: свободно ли на карте (порог
профиля min_free_vram_mib) проверяем ДО старта, загрузки ждём через POST /load и "loaded",
а 503 в самой игле не роняет прогон, а пишется в запись как error.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import pathlib
import random
import subprocess
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import needle_128k as N  # noqa: E402
import needle_160k_256k as M  # noqa: E402  # score_metrics: hit_full и hit_number раздельно

ROOT = pathlib.Path(r"C:\Projects\Strata-3060Ti")


def wait_health(port: int, proc: subprocess.Popen, limit: int = 900) -> bool:
    """Ждёт, что сервер отвечает на /health. Загрузки модели это НЕ значит: код 200 бывает и с loaded=false."""
    t0 = time.time()
    while time.time() - t0 < limit:
        if proc.poll() is not None:
            return False
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2)
            return True
        except Exception:
            time.sleep(2)
    return False


def vram_free_mib() -> int | None:
    """Свободная VRAM по nvidia-smi. None — измерить не удалось, то есть проверка не состоялась."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    for line in out.stdout.splitlines():
        if line.strip().isdigit():
            return int(line.strip())
    return None


def vram_gate(cfg: dict) -> int:
    """0 — поднимать можно, 2 — мерка не сработала, 3 — карта занята. Порог берётся из профиля."""
    need = int(cfg.get("min_free_vram_mib") or 0)
    if not need:
        return 0
    free = vram_free_mib()
    if free is None:
        print(f"[GATE] nvidia-smi не отчитался, а нужно {need} МиБ свободной VRAM — проверка не состоялась",
              file=sys.stderr)
        return 2
    if free < need:
        print(f"[GATE] GPU занят: свободно {free} МиБ, профилю нужно {need} (min_free_vram_mib) — сервер не поднимаем",
              file=sys.stderr)
        return 3
    print(f"[GATE] свободно {free} МиБ, нужно {need}")
    return 0


SWITCHER = pathlib.Path(__file__).resolve().parent / "set_build_dir_2026-11-16.py"


def current_strata_exe() -> str:
    """Текущий exe Страты по правилу носителя, через переключатель сборок (пусто - если не удалось).

    Правило разрешения путей (переменная окружения, затем файл, затем дефолт) живёт у носителя:
    своя копия в игле разошлась бы ровно тогда, когда по ней решают о пересъёме. Если носитель
    не загрузился, возвращаем '' - игла штампует профиль и не отказывает.
    """
    try:
        spec = importlib.util.spec_from_file_location("sbd_for_needle", SWITCHER)
        if spec is None or spec.loader is None:
            return ""
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        return str(mod.carrier().STRATA_EXE)
    except Exception:
        return ""


def build_stamp(cfg: dict, current_exe: str) -> tuple[str, str]:
    """Имя сборки из пути профиля и предупреждение, если профиль устарел относительно носителя.

    Сравнение по normcase: пути Windows различаются регистром, и на одном и том же движке
    ложное расхождение напечатало бы предупреждение в каждом прогоне.
    """
    exe = str(cfg.get("exe") or "").strip()
    if not exe:
        return "", ""
    name = pathlib.Path(exe).parent.name
    if not current_exe or os.path.normcase(exe) == os.path.normcase(current_exe):
        return name, ""
    return name, (f"в профиле exe={exe}, а текущая сборка носителя={current_exe}: "
                  f"игла мерит движок {name}, а не тот, что выбран переключателем")


def ctx_of_cfg(cfg: dict) -> int:
    args = cfg.get("args") or []
    if "--max-context" not in args:
        return 0
    try:
        return int(args[args.index("--max-context") + 1])
    except (ValueError, IndexError):
        return 0


def window_of_cfg(cfg: dict) -> str | None:
    """Окно снятой меры - из контекста профиля, а не из его имени.

    Профиль maxwin имя окна не несёт вовсе, а профиль ступени несёт два окна сразу; свод,
    читающий имя, терял бы иглу нового максимума. Некратный 1024 контекст окном не считается:
    такая точка не принадлежит ни одной клетке рамки, и подставлять ей окно молча нельзя.
    """
    ctx = ctx_of_cfg(cfg)
    return f"{ctx // 1024}k" if ctx and ctx % 1024 == 0 else None


def retry_after(e: urllib.error.HTTPError, default: float = 15.0) -> float:
    try:
        return float(e.headers.get("Retry-After") or default)
    except ValueError:
        return default


def wait_loaded(port: int, proc: subprocess.Popen, limit: int = 1200) -> tuple[bool, str]:
    """Дожидается loaded=true. При lazy_load POST /load поднимает движок сам; 503 с Retry-After — ждём и повторяем."""
    t0, why = time.time(), "не дождались"
    while time.time() - t0 < limit:
        if proc.poll() is not None:
            return False, "сервер завершился при загрузке"
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as r:
                if json.load(r).get("loaded"):
                    return True, ""
        except Exception as e:
            why = f"health: {type(e).__name__}: {e}"
        try:
            # serve/server.py:_own_page требует Content-Type: application/json, а _control_body — тело
            # не длиннее 64 КиБ; без этого заголовка сервер отвечает 415 и движок не грузится вовсе.
            req = urllib.request.Request(f"http://127.0.0.1:{port}/load", data=b"{}", method="POST",
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=600) as r:
                r.read()
        except urllib.error.HTTPError as e:
            why = f"load {e.code}: {e.read().decode('utf-8', 'replace')[:300]}"
            if e.code != 503:
                # 4xx — ошибка запроса, а не занятая карта: ждать 20 минут бессмысленно.
                return False, why
            time.sleep(retry_after(e))
            continue
        except Exception as e:
            why = f"load: {type(e).__name__}: {e}"
        time.sleep(2)
    return False, f"{why} за {limit:.0f} с"


def ask(port: int, model: str, prompt: str, max_tokens: int, retries: int = 3) -> tuple[str, str]:
    """Один запрос иглы. Возвращает (ответ, ошибка): пустой ответ с ошибкой — запись, а не гибель прогона."""
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}],
                       "max_tokens": max_tokens, "temperature": 0,
                       "chat_template_kwargs": {"enable_thinking": False}}).encode()
    err = ""
    for _ in range(retries):
        req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=body,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=3600) as r:
                resp = json.load(r)
            msg = (resp.get("choices") or [{}])[0].get("message", {}) or {}
            answer = msg.get("content") or ""
            if not answer.strip():
                answer = msg.get("reasoning_content") or ""
            return answer, ""
        except urllib.error.HTTPError as e:
            err = f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}"
            if e.code != 503:
                break
            time.sleep(retry_after(e))
        except Exception as e:
            err = f"{type(e).__name__}: {e}"
    return "", err


def selftest() -> int:
    """Проверка штампа сборки без движка: профиль, носитель и предупреждение."""
    checks: dict[str, bool] = {}
    checks["switcher_rule_home_exists"] = SWITCHER.is_file()
    checks["stamp_is_parent_dir_name"] = (
        build_stamp({"exe": r"F:\tmp\sync1622-build-strata\strata-q36.exe"}, "")[0]
        == "sync1622-build-strata")
    checks["config_without_exe_has_no_stamp"] = build_stamp({"model": "m"}, "F:\\x\\strata-q36.exe") == ("", "")
    # Одинаковый путь в разном регистре не обязан считаться устаревшим: иначе предупреждение
    # печаталось бы в каждом прогоне и перестало бы что-то значить.
    same = build_stamp({"exe": r"F:\tmp\sync1622-build-strata\strata-q36.exe"},
                       r"f:\tmp\sync1622-build-strata\strata-q36.exe")
    checks["same_path_case_insensitive"] = same[1] == ""
    diff = build_stamp({"exe": r"F:\tmp\sync1622-build-strata\strata-q36.exe"},
                       r"F:\tmp\sync1636-build-strata\strata-q36.exe")
    checks["different_path_warns"] = (diff[1] != "" and "sync1622-build-strata" in diff[1]
                                      and "sync1636-build-strata" in diff[1])
    checks["stamp_survives_mismatch"] = diff[0] == "sync1622-build-strata"
    # Живая цепочка: носитель обязан отдавать свой exe, иначе вся проверка молча выключится
    # на пустом значении и устаревший профиль никогда не будет замечен.
    cur = current_strata_exe()
    checks["carrier_resolves_live_exe"] = cur.endswith("strata-q36.exe") and pathlib.Path(cur).is_absolute()
    # Окно меры: из контекста профиля, а не из имени. Профиль maxwin имени окна не несёт,
    # и без этого поля игла нового максимума не попадала бы ни в одну клетку свода.
    checks["window_from_ctx_not_name"] = window_of_cfg({"args": ["--max-context", "174080"]}) == "170k"
    checks["window_frame_160k"] = window_of_cfg({"args": ["--max-context", "163840"]}) == "160k"
    checks["window_absent_ctx_is_none"] = window_of_cfg({"args": []}) is None
    checks["window_non_multiple_is_none"] = window_of_cfg({"args": ["--max-context", "174000"]}) is None
    checks["window_bad_value_is_none"] = window_of_cfg({"args": ["--max-context", "нет"]}) is None
    checks["window_names_match_grid"] = all(
        window_of_cfg({"args": ["--max-context", str(k * 1024)]}) == f"{k}k"
        for k in (64, 80, 96, 128, 160, 170, 224))
    body = pathlib.Path(__file__).read_text(encoding="utf-8")
    checks["record_carries_window"] = 'rec["window"] = window' in body
    checks["dry_run_shows_window"] = '"window": window' in body
    fails = [k for k, v in checks.items() if not v]
    if fails:
        print("selftest FAIL: " + ", ".join(fails))
        return 1
    print("selftest: ok |", " ".join(f"{k}={v}" for k, v in checks.items()))
    return 0


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--cfg", required=False,
                    help="slug harness-конфига или ПУТЬ к JSON профилю сетки")
    ap.add_argument("--tokens", type=int, default=0,
                    help="токенов в промпте (0: ctx - 4096 из --max-context конфига)")
    ap.add_argument("--port", type=int, default=8083)
    ap.add_argument("--positions", default="start,mid,end")
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--max-tokens", type=int, default=64)
    ap.add_argument("--seed", type=int, default=20261105)
    ap.add_argument("--out", default="")
    ap.add_argument("--env", action="append", default=[])
    ap.add_argument("--load-budget", type=int, default=1200,
                    help="секунд на ожидание loaded=true (движок грузится с диска минуты)")
    ap.add_argument("--no-gate", action="store_true",
                    help="не проверять свободную VRAM: только когда карта уже проверена отдельно")
    ap.add_argument("--dry-run", action="store_true",
                    help="показать разрешённый конфиг, порт и число токенов и выйти (без движка)")
    ap.add_argument("--require-current", action="store_true",
                    help="отказаться, если профиль несёт не ту сборку Страты, что выбрана переключателем")
    ap.add_argument("--selftest", action="store_true", help="проверить штамп сборки без движка")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.cfg:
        ap.error("--cfg обязателен (кроме --selftest)")

    # 16.11: профили сетки лежат в E:\tmp\grid16, а не в harness/config (75 битых конфигов,
    # удалённые деревья сборки) - поэтому --cfg принимает и путь к JSON.
    p = pathlib.Path(a.cfg)
    cfg_path = p if p.is_file() else ROOT / "harness" / "config" / f"{a.cfg}.json"
    if not cfg_path.is_file():
        print(f"конфиг не найден: {a.cfg} (искала и {cfg_path})", file=sys.stderr)
        return 2
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    # Штамп сборки обязателен: 16.11 решается смена движка по контрольному замеру, и игла,
    # поднятая по прежнему профилю, молча меряла бы старый движок в той же таблице, что и новая
    # сетка. Профиль в E:\tmp\grid16 пересобирается носителем, а очереди 2-11 читают его как есть.
    build_name, stale = build_stamp(cfg, current_strata_exe())
    if stale:
        print("СБОРКА: " + stale, file=sys.stderr)
        if a.require_current:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: --require-current, профиль устарел; "
                  "пересоберите профиль носителем (grid16 --run) или снимите флаг", file=sys.stderr)
            return 2
    ctx = ctx_of_cfg(cfg)
    # Окно - свойство снятой меры, а не имени профиля: очередь игл подставляет профиль maxwin,
    # чьё имя свод не разбирает, и мера нового максимума терялась бы для таблицы (замер
    # probe_needle_cfg_maxwin_2026-11-17: 8 клеток терялись, 4 снимались на чужом контексте).
    window = window_of_cfg(cfg)
    if a.tokens <= 0:
        if not ctx:
            print("в конфиге нет --max-context: --tokens 0 неразрешим, задайте --tokens явно",
                  file=sys.stderr)
            return 2
        a.tokens = ctx - 4096
    model_id = cfg.get("model_name") or cfg_path.stem
    if not a.dry_run and not a.out:
        ap.error("--out обязателен без --dry-run")
    if a.dry_run:
        print(json.dumps({"cfg": str(cfg_path), "model": model_id, "port": a.port,
                          "tokens": a.tokens, "env": cfg.get("env") or {},
                          "build": build_name, "window": window,
                          "tokenizer": cfg.get("tokenizer")}, ensure_ascii=False))
        return 0
    if not a.no_gate:
        rc = vram_gate(cfg)
        if rc:
            return rc
    cfg["port"] = a.port
    tmp_cfg = pathlib.Path(rf"E:\tmp\needle-{a.port}.json")
    tmp_cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    server_log = pathlib.Path(rf"E:\tmp\needle-{a.port}-server.log")

    env = dict(os.environ)
    # Профиль сетки несёт env движка (STRATA_Q36_SUPER_CHUNK, STRATA_Q36_FA_LAYER): без него
    # игла меряла бы другую конфигурацию, чем та же точка в сетке pp/tg.
    env.update(cfg.get("env") or {})
    for kv in a.env:
        k, _, v = kv.partition("=")
        env[k] = v
    with server_log.open("w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen(
            [str(ROOT / "engine" / ".venv" / "Scripts" / "python.exe"), "-m", "serve.server",
             "--engine", "strata", "--config", str(tmp_cfg), "--port", str(a.port)],
            cwd=str(ROOT / "engine"), stdout=fh, stderr=subprocess.STDOUT, env=env)
    try:
        if not wait_health(a.port, proc):
            print("server did not start", file=sys.stderr)
            return 1
        ok, why = wait_loaded(a.port, proc, a.load_budget)
        if not ok:
            print(f"model never loaded: {why}", file=sys.stderr)
            tail = server_log.read_text(encoding="utf-8", errors="replace").splitlines()[-15:]
            print("\n".join(tail), file=sys.stderr)
            return 1
        out = pathlib.Path(a.out)
        recs = []
        with out.open("w", encoding="utf-8") as fh:
            for pos in a.positions.split(","):
                for run in range(a.runs):
                    rng = random.Random(a.seed + run)
                    code = N.make_code(rng)
                    prompt = N.build(a.tokens, code, pos, a.seed + run)
                    t0 = time.time()
                    answer, err = ask(a.port, model_id, prompt, a.max_tokens)
                    rec = N.fields(model_id, cfg.get("kv", "q4_0"), pos, run, code,
                                   a.tokens, answer, (time.time() - t0) * 1000)
                    # N.fields обрезает answer до 200 знаков, а hit_number надо мерить по полному
                    # ответу - иначе код на 201-м знаке стал бы промахом.
                    rec.update(M.score_metrics(answer, code))
                    rec["cfg"] = str(cfg_path)
                    rec["build"] = build_name
                    rec["window"] = window
                    rec["port"] = a.port
                    rec["error"] = err or None
                    recs.append(rec)
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    fh.flush()
                    print(json.dumps(rec, ensure_ascii=False), flush=True)
        valid = [r for r in recs if not r["error"]]
        print("[SUM] cfg=%s tokens=%d taken=%d valid=%d errors=%d full=%d/%d number=%d/%d"
              % (a.cfg, a.tokens, len(recs), len(valid), len(recs) - len(valid),
                 sum(r["hit_full"] for r in valid), len(valid),
                 sum(r["hit_number"] for r in valid), len(valid)), flush=True)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, text=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
