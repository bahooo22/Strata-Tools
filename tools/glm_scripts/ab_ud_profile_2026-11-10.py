"""A/B по профилям Страты на UD-IQ3_S: два вопроса, один механизм, ничего не перезаписываем в дереве.

Вопрос 1 (`--set align`, окно 128k). Почему pp 522,5 (повтор — 523,8, то есть цифра воспроизводится
и холодным кэшем page cache НЕ является) против 1099,8 на 96k и 869,5 на 160k. Причина-кандидат
найдена в профиле: `strata-ud-iq3s-128k.json` — единственное окно без `env` (нет
`STRATA_Q36_FA_LAYER=all` и `STRATA_Q36_SUPER_CHUNK=4`) и без флагов `--att-mb 256` /
`--draft-vocab 8192`, которые есть в 64k/80k/96k/160k. Значит точка 128k снята на НЕДОТЮНЕННОМ
наборе и сравнивать её с соседними окнами нельзя. Профиль при этом untracked (`git status` = `??`):
дыра — не регрессия апстрима, а наша незакрытая настройка.

Вопрос 2 (`--set slots`, окно 96k). Почему q3 всё ещё медленнее q4 на том же билде: у heretic Q4_K_M
на build-q3 14 из 256 слоёв экспертов в VRAM и 2,74 ГиБ свободной VRAM, у UD-IQ3_S — 7 из 256 и
1,95 ГиБ, хотя экспертных весов в RAM у UD меньше (12,40 против 18,17 ГиБ). Мешает 0,85 ГиБ MMQ
стейджинга и резерв `--vram-reserve-mib`. Лестница резерва и att-mb — бесплатный рычаг: он ничего
не меняет в коде и проверяется за один прогон на вариант.

Варианты (`base` снимается дважды — до и после, чтобы отделить флаги от порядка запуска и прогрева
кэша):

  align:  base | env | aligned | aligned768 | base_recheck
  slots:  base | res512 | res256 | att128 | att128+res512 | base_recheck

Коммиченный профиль не меняется ни на байт: каждый вариант пишется в scratch-конфиг в E:\tmp,
лог движка варианта — тоже в E:\tmp, чтобы точки A/B не попали в `harness/logs` и сводка
`grid_coverage_2026-11-10.py` не приняла их за каноническую сетку.

    python -X utf8 ab_ud_profile_2026-11-10.py --set align
    python -X utf8 ab_ud_profile_2026-11-10.py --set slots --only res512,res256
    python -X utf8 ab_ud_profile_2026-11-10.py --set align --dry-run   # только наборы флагов

Перед прогоном скрипт проверяет, что GPU-слот свободен: если на одном из сеточных портов отвечает
`/health`, он выходит с rc=2, а не лезает вторым процессом на видеокарту.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
SCRIPTS = GLM / "scripts"
sys.path.insert(0, str(SCRIPTS))
import harness_ports as hp  # noqa: E402  — единый список наблюдаемых портов
SESSION = GLM / f"{dt.date.today():%Y-%m-%d}_session"
STRATA = pathlib.Path(r"C:\Projects\Strata-3060Ti")
HARNESS = STRATA / "harness"
CFG_DIR = HARNESS / "config"
VENV_PY = STRATA / "engine" / ".venv" / "Scripts" / "python.exe"
TMP = pathlib.Path(r"E:\tmp")
MASTER = TMP / "master.txt"
PREFILL = "2048"
BASE_PORT = 8121

# длины промпта — как в grid_run.py: та же мера, что и у канонической сетки
CHARS = {"64k": 190000, "80k": 230000, "96k": 260000, "128k": 380000, "160k": 440000}

ENV_ALIGNED = {"STRATA_Q36_FA_LAYER": "all", "STRATA_Q36_SUPER_CHUNK": "4"}

# Именованные группы, а не номера: позиционный разбор уже врал — pp читался из группы 6, которой в
# паттерне восемь, и каждый вариант A/B падал с "no such group", сжигая прогоны GPU и не оставляя
# записи в JSONL. Чейз группы по имени делает такой сдвиг невозможным.
ENGINE_RE = re.compile(
    r"prompt (?P<ptok>\d+) tokens = \d+ reused \+ \d+ read in \d+ ms"
    r" \((?P<pp>[\d.]+) tok/s\), (?P<gen>\d+) generated in \d+ ms"
    r" \((?P<tg>[\d.]+) tok/s\)")

SETS = {
    "align": ("128k", [
        ("base", {}),
        ("env", {"env_add": ENV_ALIGNED}),
        ("aligned", {"env_add": ENV_ALIGNED,
                     "args_add": ["--att-mb", "256", "--draft-vocab", "8192"]}),
        ("aligned768", {"env_add": ENV_ALIGNED,
                        "args_add": ["--att-mb", "256", "--draft-vocab", "8192"],
                        "args_set": {"--vram-reserve-mib": "768"}}),
        ("base_recheck", {}),
    ]),
    "slots": ("96k", [
        ("base", {}),
        ("res512", {"args_set": {"--vram-reserve-mib": "512"}}),
        ("res256", {"args_set": {"--vram-reserve-mib": "256"}}),
        ("att128", {"args_set": {"--att-mb": "128"}}),
        ("att128res512", {"args_set": {"--att-mb": "128", "--vram-reserve-mib": "512"}}),
        ("base_recheck", {}),
    ]),
}


def derive(base: dict, spec: dict, name: str, port: int, window: str) -> dict:
    cfg = json.loads(json.dumps(base))          # независимая копия
    args = list(cfg["args"])
    for flag, value in (spec.get("args_set") or {}).items():
        if flag not in args:
            raise SystemExit(f"[FAIL] {name}: флаг {flag} не задан в профиле {window} — "
                             f"вариант его не переопределит, нужен args_add")
        args[args.index(flag) + 1] = value
    extra = list(spec.get("args_add") or [])
    for i in range(0, len(extra), 2):
        flag, value = extra[i], extra[i + 1]
        if flag in args:
            raise SystemExit(f"[FAIL] {name}: флаг {flag} уже в профиле — вариант не изолирован")
        args += [flag, value]
    cfg["args"] = args
    env = dict(cfg.get("env") or {})
    env.update(spec.get("env_add") or {})
    cfg["env"] = env
    cfg["port"] = port
    cfg["log"] = str(TMP / f"ab-ud{window}-{name}.log")
    return cfg


def port_free(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) != 0


def health(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def fill(rec: dict, block: str) -> dict:
    """Собирает в rec всё, что видно из куска журнала движка.

    Одна и та же функция работает на прогоне и на самоконтроле (`--selftest`), иначе контроль
    проверял бы другой код, а не тот, что снимает цифры.
    """
    for line in block.splitlines():
        s = line.strip()
        if "tensors (layout checked)" in s:
            rec["on_gpu"] = s
        if "hybrid experts:" in s:
            rec["hybrid"] = s.split("hybrid experts:")[1].strip()
        if "of VRAM free" in s:
            rec["vram_free"] = s
        if "layers pinned" in s:
            rec["pinned"] = s
        m = ENGINE_RE.search(s)
        if m and "prompt" in s and "generated" in s:
            rec["engine_line"] = s
            rec["prompt_tokens"] = int(m.group("ptok"))
            rec["pp"] = float(m.group("pp"))
            rec["tg"] = float(m.group("tg"))
            rec["answer"] = int(m.group("gen"))
    return rec


def selftest() -> int:
    """Парсер меряет себя на строке движка, где pp и tg заведомо разного порядка.

    Саботаж обязателен: без него зелёный контроль означает лишь «функция не упала».
    """
    ok_line = ("prompt 131072 tokens = 0 reused + 131072 read in 251 ms (521.9 tok/s), "
               "256 generated in 18400 ms (13.9 tok/s)")
    got = fill({}, ok_line)
    want = {"prompt_tokens": 131072, "pp": 521.9, "tg": 13.9, "answer": 256}
    bad = 0
    for key, value in want.items():
        if got.get(key) != value:
            print(f"[FAIL] {key}: ждали {value}, парсер дал {got.get(key)}")
            bad += 1
    # сдвиг pp<->tg ловится именно здесь: числа разной величины
    if got.get("pp") and got.get("pp") < got.get("tg"):
        print(f"[FAIL] pp ({got['pp']}) меньше tg ({got['tg']}) — группы перепутаны местами")
        bad += 1
    # саботаж 1: неполная строка (нет хвоста про генерацию) не должна давать цифру pp вообще
    if fill({}, "prompt 100 tokens = 0 reused + 100 read in 1 ms (1.0 tok/s)").get("pp") is not None:
        print("[FAIL] парсер проглотил неполную строку: pp появился без хвоста 'generated'")
        bad += 1
    # саботаж 2: строка с другим порядком чисел (сгенерировано раньше prompt) не должна парситься
    if fill({}, "generated 256 in 1 ms (13.9 tok/s), prompt 131072 tokens = 0 reused + 131072 "
                 "read in 251 ms (521.9 tok/s)").get("pp") is not None:
        print("[FAIL] парсер согласен на переставленные местами части строки — мера не держит порядок")
        bad += 1
    print(f"[самоконтроль] {'ок' if not bad else f'ПРОВАЛ ({bad})'}")
    return 0 if not bad else 1


def run_one(base: dict, name: str, spec: dict, port: int, window: str) -> dict:
    cfg = derive(base, spec, name, port, window)
    chars = CHARS[window]
    scratch = TMP / f"ab-ud{window}-{name}.json"
    scratch.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    engine_log = pathlib.Path(cfg["log"])
    server_log = TMP / f"ab-ud{window}-{name}-server.log"
    log_start = engine_log.stat().st_size if engine_log.exists() else 0
    text = MASTER.read_text(encoding="utf-8", errors="replace")[:chars]

    with server_log.open("w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen(
            [str(VENV_PY), "-m", "serve.server", "--engine", "strata",
             "--config", str(scratch), "--port", str(port)],
            cwd=str(STRATA / "engine"), stdout=fh, stderr=subprocess.STDOUT)
    resp = None
    t0 = time.time()
    try:
        for _ in range(150):
            if health(port):
                break
            if proc.poll() is not None:
                raise RuntimeError(f"сервер упал на старте (rc={proc.returncode}), см. {server_log}")
            time.sleep(2)
        else:
            raise RuntimeError("сервер не поднялся за 300 с")
        body = json.dumps({"model": cfg.get("model_name", "ud-iq3s"),
                           "messages": [{"role": "user", "content": text}],
                           "max_tokens": 256, "temperature": 0}).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=body,
                                     headers={"Content-Type": "application/json"})
        for attempt in range(60):
            try:
                with urllib.request.urlopen(req, timeout=3600) as r:
                    resp = json.load(r)
                break
            except urllib.error.HTTPError as e:
                if e.code != 503 or attempt == 59:
                    raise
                time.sleep(5)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()

    block = engine_log.read_text(encoding="utf-8", errors="replace")[log_start:]
    rec = {"variant": name, "set": None, "window": window, "port": port, "chars": chars,
           "seconds": round(time.time() - t0, 1), "args": cfg["args"], "env": cfg["env"],
           "started": dt.datetime.now().isoformat(timespec="seconds"),
           "engine_line": None, "pp": None, "tg": None, "prompt_tokens": None, "answer": None,
           "hybrid": None, "vram_free": None, "on_gpu": None, "pinned": None,
           "scratch_cfg": str(scratch), "engine_log": str(engine_log)}
    if resp:
        rec["usage"] = resp.get("usage")
        rec["finish"] = (resp.get("choices") or [{}])[0].get("finish_reason")
    return fill(rec, block)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", dest="setname", default="align", choices=sorted(SETS))
    ap.add_argument("--window", default="", help="переопределить окно набора")
    ap.add_argument("--only", default="", help="имена вариантов через запятую")
    ap.add_argument("--dry-run", action="store_true", help="только наборы флагов, GPU не трогать")
    ap.add_argument("--selftest", action="store_true",
                    help="проверить разбор строки движка на эталоне и саботаже, GPU не трогать")
    a = ap.parse_args()

    if a.selftest:
        return selftest()

    window, plan_all = SETS[a.setname]
    if a.window:
        window = a.window
    wanted = {s.strip() for s in a.only.split(",") if s.strip()}
    plan = [v for v in plan_all if not wanted or v[0] in wanted]

    if a.dry_run:
        base = json.loads((CFG_DIR / f"strata-ud-iq3s-{window}.json").read_text(encoding="utf-8"))
        for name, spec in plan:
            cfg = derive(base, spec, name, BASE_PORT, window)
            print(f"{name:14} env={cfg['env']}")
            print(f"{'':14} args={' '.join(cfg['args'])}")
        return 0

    cfg_path = CFG_DIR / f"strata-ud-iq3s-{window}.json"
    if not cfg_path.exists():
        print(f"[FAIL] нет профиля {cfg_path}", file=sys.stderr)
        return 1
    base = json.loads(cfg_path.read_text(encoding="utf-8"))
    if not MASTER.exists():
        print(f"[FAIL] нет промпта {MASTER} — мера не состоится", file=sys.stderr)
        return 1
    busy = hp.live()
    if busy:
        print(f"[FAIL] GPU-слот занят: порты {busy} отвечают — очередь ещё идёт", file=sys.stderr)
        return 2

    out = SESSION / f"ab-ud{a.setname}-{window}-{dt.date.today():%Y-%m-%d}.jsonl"
    rc_all = 0
    for i, (name, spec) in enumerate(plan):
        port = BASE_PORT + i
        if not port_free(port):
            print(f"[FAIL] порт {port} занят для варианта {name}", file=sys.stderr)
            rc_all |= 1
            break
        print(f"\n=== {a.setname}/{name} {window} port={port} chars={CHARS[window]} ===", flush=True)
        try:
            rec = run_one(base, name, spec, port, window)
        except Exception as e:
            # упавший вариант записываем в тот же JSONL: иначе отсутствующая строка неотличима от
            # варианта, который никто не собирался снимать, и серия выглядит недоделанной, а не упавшей
            with out.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"variant": name, "set": a.setname, "window": window,
                                     "port": port, "error": str(e)}, ensure_ascii=False) + "\n")
            print(json.dumps({"variant": name, "error": str(e)}, ensure_ascii=False), flush=True)
            rc_all |= 1
            continue
        rec["set"] = a.setname
        with out.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if rec["pp"] is None:
            print(f"[FAIL] {name}: движок не выдал строку prompt/generated — pp не снят, "
                  f"см. {rec['engine_log']}", flush=True)
            rc_all |= 1
        print(json.dumps({k: rec.get(k) for k in ("variant", "pp", "tg", "prompt_tokens",
                                                  "seconds", "hybrid", "vram_free", "finish")},
                         ensure_ascii=False), flush=True)
        print(f"  engine: {rec['engine_line']}", flush=True)
    print(f"\n[ab] -> {out} rc={rc_all}")
    return rc_all


if __name__ == "__main__":
    sys.exit(main())
