"""Одна точка стокового сервера (llama.cpp или Strata) по клиентским таймингам.

    python stock_point.py --engine strata|llama --ctx 8192 --chars 6000 --port 8093 \
        --cwd <dir> -- <exe и его аргументы...>

Мера одинакова для обоих движков: POST /v1/chat/completions со stream, temperature 0.
pp   = prompt_tokens / (первый токен − старт запроса)
tg   = (completion_tokens − 1) / (последний токен − первый токен)
ttft = первый токен − старт запроса
Промпт — E:\\tmp\\master.txt[:chars]. Ответ и тайминги пишутся в JSONL, сервер терминируется.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

MASTER = pathlib.Path(r"E:\tmp\master.txt")
OUT_DIR = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")


def wait_health(port: int, proc: subprocess.Popen, budget: int) -> None:
    t0 = time.time()
    while time.time() - t0 < budget:
        if proc.poll() is not None:
            raise RuntimeError(f"сервер завершился с кодом {proc.returncode} до /health")
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
                if r.status == 200:
                    return
        except Exception:
            pass
        time.sleep(2)
    raise RuntimeError(f"/health не поднялся за {budget} с")


def ask(port: int, model: str, prompt: str, max_tokens: int, busy_wait: int = 0) -> dict:
    body = {"model": model, "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens, "temperature": 0, "stream": True,
            "stream_options": {"include_usage": True}}
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions",
                                 data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    # /health у обвязки Страты отвечает раньше, чем движок поднял веса: 503 — это «ещё грузится».
    # Ожидание загрузки не входит в TTFT, поэтому t0 ставим после принятия соединения.
    resp = None
    for attempt in range(max(1, busy_wait // 5 + 1)):
        try:
            resp = urllib.request.urlopen(req, timeout=7200)
            break
        except urllib.error.HTTPError as e:
            if e.code == 503 and attempt < busy_wait // 5:
                time.sleep(5)
                continue
            detail = ""
            try:
                detail = (e.read() or b"").decode("utf-8", "replace")[:400]
            except Exception:  # noqa: BLE001 - текст ошибки не должен заслонять сам код
                pass
            raise RuntimeError(f"HTTP {e.code}: {detail or e.reason}") from e
    text: list[str] = []
    usage: dict = {}
    t0 = time.perf_counter()
    t_first = t_last = None
    with resp as r:
        for raw in r:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if payload == "[DONE]":
                break
            try:
                obj = json.loads(payload)
            except json.JSONDecodeError:
                continue
            if obj.get("usage"):
                usage = obj["usage"]
            delta = ((obj.get("choices") or [{}])[0].get("delta") or {})
            piece = delta.get("content") or delta.get("reasoning_content") or ""
            if piece:
                now = time.perf_counter()
                if t_first is None:
                    t_first = now
                t_last = now
                text.append(piece)
    if usage.get("completion_tokens") and not text:
        raise RuntimeError("стрим не принёс ни одного токена")
    pt = int(usage.get("prompt_tokens") or 0)
    ct = int(usage.get("completion_tokens") or max(1, len(text)))
    if t_first is None:
        raise RuntimeError("ответ без токенов")
    ttft = t_first - t0
    gen = (t_last - t_first) if ct > 1 else 0.0
    return {"prompt_tokens": pt, "completion_tokens": ct, "ttft_s": round(ttft, 3),
            "pp": round(pt / ttft, 1) if ttft > 0 else None,
            "tg": round((ct - 1) / gen, 2) if gen > 0 else None,
            "wall_s": round(t_last - t0, 1), "answer": "".join(text)[:400]}


def over_tokens(msg: str) -> int | None:
    """Токены промпта, не влезшего в окно, по дословным отказам обоих серверов.

    Калибровка отношения токенов к символам ставится по короткому срезу master.txt и потому
    ошибается: начало файла плотнее остального, реальная длина выходит другой. Страховка —
    автоподбор по фактическому числу из отказа, поэтому мерка обязана разбирать все формулировки:
    Страта (engine/serve/server.py:6016,6023) пишет «prompt (N tokens)», llama.cpp
    (tools/server/server-context.cpp:3200,3209) — «request (N tokens) ...» и «input (N tokens) ...».
    """
    m = re.search(r"(?:prompt|request|input) \((\d+) tokens\)", msg)
    return int(m.group(1)) if m else None


def selftest() -> int:
    # Строки сняты дословно из исходников обоих серверов, не по памяти.
    cases = [
        ('HTTP 400: request exceeds the context window: prompt (86590 tokens) + max tokens (64) '
         'exceeds the context (98304); requests are never truncated', 86590),
        ('HTTP 400: request exceeds the context window: prompt (86590 tokens) leaves no room to '
         'answer in the context (98304); requests are never truncated', 86590),
        ('HTTP 500: request (65128 tokens) exceeds the available context size (65536 tokens), '
         'try increasing it', 65128),
        ('HTTP 500: input (65128 tokens) is larger than the max context size (65536 tokens). skipping',
         65128),
        ('HTTP 503: engine is loading', None),
    ]
    rc = 0
    for msg, want in cases:
        got = over_tokens(msg)
        if got != want:
            print(f"[FAIL] ждали {want}, получили {got}: {msg[:80]}")
            rc = 1
    # Саботаж: число окна не должно попадать вместо числа промпта — вторая скобка ближе к «context».
    if over_tokens('request (100 tokens) exceeds the available context size (999999 tokens)') != 100:
        print("[FAIL] саботаж: разобрано не то число")
        rc = 1
    print("selftest: OK" if rc == 0 else "selftest: ПЛОХО")
    return rc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true", help="проверить разбор отказа по длине промпта")
    ap.add_argument("--engine", choices=["strata", "llama"])
    ap.add_argument("--ctx", type=int, default=None)
    ap.add_argument("--chars", type=int, help="приблизительная длина промпта в символах")
    ap.add_argument("--fill", type=float, default=0.90,
                    help="доля окна под промпт, когда --chars не задан")
    ap.add_argument("--reserve", type=int, default=128, help="запас токенов под шаблон чата")
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--cwd", default=None)
    ap.add_argument("--model", default="stock")
    ap.add_argument("--max-tokens", type=int, default=64)
    ap.add_argument("--boot-budget", type=int, default=900)
    ap.add_argument("--tag", default=None)
    ap.add_argument("--log", default=None)
    ap.add_argument("--busy-wait", type=int, default=0, help="сколько секунд терпеть 503 (загрузка весов у Страты)")
    ap.add_argument("--strata-config", default=None,
                    help="база конфига Страты; в cmd плейсхолдер @CFG@ заменится на подставленный в ctx/port вариант")
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.engine or not a.ctx or not a.port:
        raise SystemExit("нужны --engine, --ctx и --port (или --selftest)")
    cmd = a.cmd[1:] if a.cmd and a.cmd[0] == "--" else a.cmd
    if not cmd:
        raise SystemExit("не передана команда запуска")

    if a.strata_config:
        cfg = json.loads(pathlib.Path(a.strata_config).read_text(encoding="utf-8"))
        args = cfg["args"]
        args[args.index("--max-context") + 1] = str(a.ctx)
        cfg["port"] = a.port
        tmp = pathlib.Path(rf"E:\tmp\stock-strata-{a.port}.json")
        tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        cmd = [str(tmp) if part == "@CFG@" else part for part in cmd]
        result_cfg = str(tmp)
    else:
        result_cfg = None

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    log_path = pathlib.Path(a.log) if a.log else OUT_DIR / f"stock-{a.engine}-{a.ctx}.log"
    master = MASTER.read_text(encoding="utf-8", errors="replace")
    with log_path.open("w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen(cmd, cwd=a.cwd, stdout=fh, stderr=subprocess.STDOUT)
    result: dict = {"engine": a.engine, "ctx": a.ctx, "tag": a.tag or "run", "cmd": cmd,
                    "config": result_cfg, "log": str(log_path)}
    rc = 1
    try:
        wait_health(a.port, proc, a.boot_budget)
        warm = ask(a.port, a.model, "ping " + "x" * 512, 8, a.busy_wait)
        # Обвязка Страты не обрезает промпт, а отвечает 400 с фактическим числом токенов:
        # длина ставится по калибровке отношения токенов к символам, а 400 служит страховкой.
        cal_chars = max(512, min(4096, int(a.ctx * 1.6)))
        cal = ask(a.port, a.model, master[:cal_chars], 1, a.busy_wait)
        ratio = cal["prompt_tokens"] / cal_chars
        budget = max(64, int(a.ctx * a.fill) - a.reserve - a.max_tokens)
        chars = a.chars or max(512, int(budget / ratio))
        tries = 0
        while True:
            try:
                point = ask(a.port, a.model, master[:chars], a.max_tokens, a.busy_wait)
                break
            except RuntimeError as e:
                over = over_tokens(str(e))
                if over is None or tries >= 3:
                    raise
                chars = max(512, int(chars * budget / over))
                tries += 1
        result.update({"chars": chars, "tokens_per_char": round(ratio, 4), "fits_after_retries": tries,
                       "warm": {k: warm[k] for k in ("prompt_tokens", "completion_tokens", "ttft_s", "pp", "tg")},
                       **point})
        rc = 0
    except Exception as e:  # noqa: BLE001 - точка должна быть записана даже с причиной отказа
        result["error"] = f"{type(e).__name__}: {e}"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=60)
        except subprocess.TimeoutExpired:
            proc.kill()
    out = OUT_DIR / f"stock-{a.engine}-{a.ctx}-{result['tag']}.jsonl"
    with out.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(result, ensure_ascii=False) + "\n")
    print(json.dumps(result, ensure_ascii=False))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
