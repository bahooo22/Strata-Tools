r"""UD-IQ3_S против общей модели (HauhauCS IQ4_XS): скорость по пяти окнам и точность иглами.

    python ud_iq3s_vs_hauhaucs_2026-11-09.py            # всё: сетка обеих моделей, затем иглы
    python ud_iq3s_vs_hauhaucs_2026-11-09.py --only grid  # только pp/tg
    python ud_iq3s_vs_hauhaucs_2026-11-09.py --only needle

Зачем второй моделью идёт HauhauCS IQ4_XS, а не KAT: UD - общая модель, KAT-Coder - кодовая,
сравнивать их иглами нечестно (замечание пользователя 09.11). HauhauCS та же архитектура и тот же
класс задачи, а точек ncmoe 33 на нём в llama нет ни в одной серии (см. scripts/chart_data.py:361),
поэтому вторую линию снимают сегодня при identical-флагах, а не берут цифры из README.

Сетка вызывает llama_grid.py (ncmoe 33 на всех окнах, -ub 2048/2048/8192/8192/8192, промпт
E:\\tmp\\master.txt, ответ 256, greedy) - тот же метод, что у линий heretic-q4km и llmfan-q5.
Иглы поднимают llama-server сами и переиспользуют один запуск на (модель, окно): 4 запроса
(позиции mid,end x 2 повтора), тот же метод сборки промпта и подсчёта, что в needle_128k.py
(kv-тег "q4_0", seed 20261105), токены 78000 на 96k и 117000 на 128k.

Перед каждым прогоном - гейт свободной карты (не ниже MIN_FREE_MIB) и проверка, что порт пуст:
прогоны по определению одиночные, иначе pp и tg врут.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import pathlib
import random
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import needle_128k as N  # noqa: E402

HERE = pathlib.Path(__file__).resolve()
GLM = HERE.parent.parent
SESSION = GLM / f"{dt.date.today():%Y-%m-%d}_session"
LLAMA_GRID = HERE.with_name("llama_grid.py")
CUDA_BIN = r"F:\CUDA\cuda-13.3\bin"
SERVER = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti\llama-master\build-master\bin\llama-server.exe")

MODELS = {
    "ud-iq3s": r"D:\Strata\models\Qwen3.6-35B-A3B-UD-IQ3_S.gguf",
    "hauhaucs-iq4xs": r"D:\Strata\models\HauhauCS\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf",
}
FAMILY = {"ud-iq3s": "ud-iq3s", "hauhaucs-iq4xs": "hauhaucs-iq4xs-ref"}
WINDOWS = ["64k", "80k", "96k", "128k", "160k"]
CTX = {"64k": 65536, "80k": 81920, "96k": 98304, "128k": 131072, "160k": 163840}
UB = {"64k": 2048, "80k": 2048, "96k": 8192, "128k": 8192, "160k": 8192}
NCMOE = 33
PORT = 8081
MIN_FREE_MIB = 7000
NEEDLE = {"96k": 78000, "128k": 117000}
POSITIONS = ["mid", "end"]
RUNS = 2
SEED = 20261105


def free_vram_mib() -> int | None:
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


def port_free(port: int) -> bool:
    try:
        out = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return False
    return f":{port} " not in out.stdout


def gate(what: str) -> int:
    """0 — можно поднимать, иначе — прогон не состоялся по внешней причине."""
    free = free_vram_mib()
    if free is None:
        print(f"[GATE] {what}: nvidia-smi не отчитался — проверка не состоялась", flush=True)
        return 2
    if free < MIN_FREE_MIB:
        print(f"[GATE] {what}: свободно {free} МиБ, нужно {MIN_FREE_MIB} — карта занята, не поднимаем", flush=True)
        return 3
    if not port_free(PORT):
        print(f"[GATE] {what}: порт {PORT} занят — прогон будет не одиночным", flush=True)
        return 4
    print(f"[GATE] {what}: свободно {free} МиБ, порт {PORT} пуст", flush=True)
    return 0


class Sampler:
    """Максимум занятой VRAM во время прогона: тот же гейт запаса, что в аудите 09.11."""

    def __init__(self, every: float = 5.0):
        self.every = every
        self.peak = 0
        self._stop = threading.Event()
        self._th = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        while not self._stop.is_set():
            used = 8192 - (free_vram_mib() or 8192)
            self.peak = max(self.peak, used)
            self._stop.wait(self.every)

    def __enter__(self):
        self._th.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._th.join(timeout=self.every + 2)
        return False


def http(url: str, body: dict, timeout: int = 5400) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def wait_health(proc: subprocess.Popen, limit: int = 900) -> bool:
    t0 = time.time()
    while time.time() - t0 < limit:
        if proc.poll() is not None:
            return False
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=3)
            return True
        except Exception:
            time.sleep(2)
    return False


def run_160k(model_key: str) -> int:
    """160k мимо llama_grid.py: тот не пробрасывает --timeout, а клиентские 3600 с на этом окне
    уже рвали прогон llmfan Q5 08.11 (обрыв на 106 496 токенах). Здесь live_llama_128k.py с 5400 с."""
    fam = FAMILY[model_key]
    out = SESSION / f"grid-{fam}-{dt.date.today():%Y-%m-%d}.jsonl"
    cmd = [sys.executable, str(HERE.with_name("live_llama_128k.py")),
           "--model", MODELS[model_key], "--tag", f"{fam}-160k-p1", "--ctx", str(CTX["160k"]),
           "--ncmoe", str(NCMOE), "--ub", str(UB["160k"]), "--batch", "2048",
           "--fill", "440000", "--cpt", "1.0", "--n", "256", "--port", str(PORT),
           "--timeout", "5400"]
    print(f"\n=== 160k {model_key} (timeout 5400 c) ===", flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=7200)
    for line in reversed(r.stdout.splitlines()):
        if line.strip().startswith("{"):
            try:
                rec = json.loads(line.strip())
            except json.JSONDecodeError:
                continue
            rec.update({"family": fam, "window": "160k", "pass": 1, "model_path": MODELS[model_key]})
            with out.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(f"  160k {model_key}: {rec.get('prompt_n')} ток / {rec.get('pp')} pp / "
                  f"{rec.get('tg')} tg за {rec.get('seconds')} c", flush=True)
            return 0
    print(f"  160k {model_key}: FAIL {(r.stdout + r.stderr)[-300:]}", flush=True)
    return 1


def run_grid(tag: str) -> int:
    """Сетка pp/tg обеими моделями через llama_grid.py; журнал пишет в SESSION."""
    rc = 0
    for key in ("ud-iq3s", "hauhaucs-iq4xs"):
        cmd = [sys.executable, str(LLAMA_GRID), "--family", FAMILY[key], "--model", MODELS[key],
               "--windows", ",".join(w for w in WINDOWS if w != "160k"), "--passes", "1",
               "--ncmoe", str(NCMOE), "--port", str(PORT)]
        print(f"\n=== сетка {key} ({tag}, 64k..128k) ===", flush=True)
        print(" ".join(cmd), flush=True)
        rc |= subprocess.run(cmd).returncode
        rc |= run_160k(key)
    return rc


def needle_one(model_key: str, window: str, out_path: pathlib.Path) -> list[dict]:
    """Один запуск сервера, 4 иглы (mid,end x 2 повтора), greedy, ответы 32 токена."""
    tokens = NEEDLE[window]
    cmd = [str(SERVER), "-m", MODELS[model_key], "-c", str(CTX[window]), "--n-cpu-moe", str(NCMOE),
           "-ngl", "99", "-ctk", "q4_0", "-ctv", "q4_0", "-fa", "on", "-ub", str(UB[window]),
           "-b", "2048", "--host", "127.0.0.1", "--port", str(PORT), "-t", "6", "-tb", "8", "-np", "1",
           "--load-mode", "none", "--alias", f"needle-{model_key}-{window}"]
    env = dict(os.environ)
    env["PATH"] = CUDA_BIN + ";" + env.get("PATH", "")
    log = pathlib.Path(rf"E:\tmp\needle-llama-{model_key}-{window}.log")
    recs: list[dict] = []
    with Sampler() as samp, log.open("w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT, env=env)
        try:
            if not wait_health(proc, limit=900):
                recs.append({"model": model_key, "window": window, "error": "server did not start",
                             "log": str(log)})
                return recs
            for pos in POSITIONS:
                for run in range(RUNS):
                    seed = SEED + int(hashlib.sha1(("q4_0" + pos).encode()).hexdigest()[:6], 16) % 1000 + run
                    code = N.make_code(random.Random(seed))
                    prompt = N.build(tokens, code, pos, SEED + run)
                    t0 = time.time()
                    try:
                        data = http(f"http://127.0.0.1:{PORT}/completion",
                                    {"prompt": prompt, "n_predict": 32, "temperature": 0,
                                     "cache_prompt": False})
                        answer = data.get("content") or ""
                        rec = N.fields("llama", "q4_0", pos, run, code, tokens, answer,
                                        (time.time() - t0) * 1000)
                        rec.update({"model": model_key, "window": window, "ctx": CTX[window],
                                    "ncmoe": NCMOE, "ub": UB[window],
                                    "prompt_sha1_full": hashlib.sha1(prompt.encode()).hexdigest()[:12],
                                    "answer_n": (data.get("timings") or {}).get("predicted_n")})
                    except (urllib.error.URLError, TimeoutError) as exc:
                        rec = {"model": model_key, "window": window, "position": pos, "run": run,
                               "code": code, "tokens": tokens, "hit": 0, "partial": 0.0,
                               "error": f"{type(exc).__name__}: {exc}"[:200]}
                    recs.append(rec)
                    with out_path.open("a", encoding="utf-8") as jf:
                        jf.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    hits = sum(1 for r in recs if r.get("hit"))
                    print(f"  {model_key} {window} {pos}#{run}: hit={rec.get('hit')} "
                          f"partial={rec.get('partial')} ({hits}/{len(recs)})", flush=True)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=25)
            except subprocess.TimeoutExpired:
                proc.kill()
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, text=True)
            recs.append({"model": model_key, "window": window, "kind": "vram",
                         "vram_peak_mib": samp.peak, "vram_headroom_mib": 8192 - samp.peak,
                         "ncmoe": NCMOE, "ub": UB[window]})
            with out_path.open("a", encoding="utf-8") as jf:
                jf.write(json.dumps(recs[-1], ensure_ascii=False) + "\n")
            print(f"  пик {samp.peak} МиБ, запас {8192 - samp.peak} МиБ", flush=True)
    return recs


def run_needle(out_path: pathlib.Path) -> int:
    rc = 0
    for window in ("96k", "128k"):
        for model_key in ("ud-iq3s", "hauhaucs-iq4xs"):
            if gate(f"needle {model_key} {window}"):
                rc = 1
                continue
            print(f"\n=== иглы {model_key} на {window} ({NEEDLE[window]} токенов) ===", flush=True)
            recs = needle_one(model_key, window, out_path)
            if any(r.get("error") for r in recs):
                rc = 1
    return rc


def summary() -> None:
    grid_dir = sorted(SESSION.glob("grid-ud-iq3s-*.jsonl")) + sorted(SESSION.glob("grid-hauhaucs-iq4xs-ref-*.jsonl"))
    print("\n=== сводка: pp/tg по окнам ===")
    rows: dict[str, dict[str, str]] = {}
    for f in grid_dir:
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            rows.setdefault(r.get("window", "?"), {})[r.get("family", "?")] = (
                f"{r.get('prompt_n')} ток: {r.get('pp')} pp / {r.get('tg')} tg за {r.get('seconds')} c")
    for w in WINDOWS:
        got = rows.get(w, {})
        print(f"{w:>5} ud={got.get('ud-iq3s', 'нет точки')}")
        print(f"{'':>5} hauhaucs={got.get('hauhaucs-iq4xs-ref', 'нет точки')}")
    nfile = next(iter(sorted(SESSION.glob("needle-ud-vs-hauhaucs-*.jsonl"), reverse=True)), None)
    if nfile:
        print("\n=== сводка: иглы (hit из 4 на окно) ===")
        tally: dict[tuple[str, str], list[int]] = {}
        vram: dict[tuple[str, str], str] = {}
        for line in nfile.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            key = (r.get("model", "?"), r.get("window", "?"))
            if r.get("kind") == "vram":
                vram[key] = f"пик {r.get('vram_peak_mib')} / запас {r.get('vram_headroom_mib')} МиБ"
                continue
            if not r.get("position"):
                continue
            t = tally.setdefault(key, [0, 0])
            t[1] += 1
            t[0] += 1 if r.get("hit") else 0
        want = RUNS * len(POSITIONS)
        for (model, window), (hit, total) in sorted(tally.items()):
            note = "" if total == want else f"  записей {total} из {want} — были отказы запросов"
            print(f"{model:>14} {window:>5}: {hit}/{want} попаданий (записей {total}) "
                  f"{vram.get((model, window), '')}{note}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=("grid", "needle", "all"), default="all")
    a = ap.parse_args()
    SESSION.mkdir(parents=True, exist_ok=True)
    rc = 0
    if a.only in ("grid", "all"):
        rc |= run_grid("pp/tg, ncmoe 33, master.txt")
    if a.only in ("needle", "all"):
        rc |= run_needle(SESSION / f"needle-ud-vs-hauhaucs-{dt.date.today():%Y-%m-%d}.jsonl")
    summary()
    print(f"\n[done] rc={rc}; журнал в {SESSION}", flush=True)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
