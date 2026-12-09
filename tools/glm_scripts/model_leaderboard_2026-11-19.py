#!/usr/bin/env python
"""Leaderboard for the local Qwen3.6 models: speed (pp/tg) and checked quality, separately and together.

Two groups (--group coder|general|all):
  coder   : huihui-q5km, Huihui-IQ4_XS, KAT-IQ4_XS, KAT-q5km
  general : HauhauCS-IQ4_NL, HauhauCS-IQ4_XS, heretic-Q5_K_M

Speed: the engine's own line "prompt N tokens ... (X tok/s), M generated ... (Y tok/s)" from a fixed
prompt (--speed-chars, default 32000) and --speed-tokens (default 128), median of --repeats runs.
Quality: the same serve answers small tasks whose answers are checked by code:
  coder   - 8 Python tasks, the generated function executed against asserts in a subprocess sandbox;
  general - 14 tasks with a single normalised answer (arithmetic, JSON, extraction, units, facts).
Combined (inside a group): 0.7 * quality_norm + 0.3 * speed_norm, norms divide by the group's best
(--wq/--ws change the weights).  A Pareto front is printed too, because weights are a choice.

Model carrier: G: (HDD) is refused for timing (the stand rule: only D: SSD is comparable).
Exit codes: 0 report written; 1 setup; 2 a run failed for every model; 3 stand busy.
"""
import argparse
import json
import os
import pathlib
import re
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

D = pathlib.Path(r"D:\Strata\models")
SESSION = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-19_session")
OUT = SESSION / "leaderboard"

MODELS = {
    "huihui-q5km":   (r"D:\Strata\models\katcoder\huihui-qwen3.6-35b-a3b-claude-4.7-opus-abliterated-q5_k_m-ssm-f32.gguf", "coder"),
    "huihui-iq4xs":  (r"D:\Strata\models\Huihui\Huihui-Qwen3.6-35B-A3B-Claude-4.7-Opus-abliterated.i1-IQ4_XS.gguf", "coder"),
    "kat-iq4xs":     (r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf", "coder"),
    "kat-q5km":      (r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-Q5_K_M-ssm-f32.gguf", "coder"),
    "huihui-iq4xs-general": (r"D:\Strata\models\Huihui\Huihui-Qwen3.6-35B-A3B-Claude-4.7-Opus-abliterated.i1-IQ4_XS.gguf", "general"),   # 21.11: та же модель в роли общей
    "hauhau-iq4nl":  (r"D:\Strata\models\HauhauCS\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_NL.gguf", "general"),
    "hauhau-iq4xs":  (r"D:\Strata\models\HauhauCS\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf", "general"),
    "heretic-q5km":  (r"D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Q5_K_M.gguf", "general"),
}

CODER_TASKS = [
    ("sum_list(xs)", "Return the sum of a list of ints.",
     "def sum_list(xs):",
     "assert sum_list([]) == 0\nassert sum_list([1,2,3]) == 6\nassert sum_list([-5,5,2]) == 2"),
    ("is_palindrome(s)", "Return True if s reads the same ignoring case and spaces.",
     "def is_palindrome(s):",
     "assert is_palindrome('A man a plan a canal Panama')\nassert not is_palindrome('abc')\nassert is_palindrome('')"),
    ("fizzbuzz(n)", "Return a list of strings for 1..n: Fizz for %3, Buzz for %5, FizzBuzz for both.",
     "def fizzbuzz(n):",
     "assert fizzbuzz(5) == ['1','2','Fizz','4','Buzz']\nassert fizzbuzz(15)[-1] == 'FizzBuzz'"),
    ("binary_search(a, x)", "Sorted list a; return the index of x or -1.",
     "def binary_search(a, x):",
     "assert binary_search([1,3,5,7], 5) == 2\nassert binary_search([1,3], 2) == -1\nassert binary_search([], 1) == -1"),
    ("merge_intervals(p)", "Merge overlapping [a,b] intervals, sorted by start.",
     "def merge_intervals(p):",
     "assert merge_intervals([[1,3],[2,6],[8,10]]) == [[1,6],[8,10]]\nassert merge_intervals([]) == []"),
    ("top_word(text)", "Return the most frequent lower-case word (split on whitespace, strip punctuation).",
     "def top_word(text):",
     "assert top_word('a b a, c a') == 'a'\nassert top_word('X y x') == 'x'"),
    ("flatten(x)", "Flatten arbitrarily nested lists into one list.",
     "def flatten(x):",
     "assert flatten([1,[2,[3,4]],5]) == [1,2,3,4,5]\nassert flatten([]) == []"),
    ("gcd(a, b)", "Return the greatest common divisor (Euclid).",
     "def gcd(a, b):",
     "assert gcd(12,18) == 6\nassert gcd(7,13) == 1\nassert gcd(0,5) == 5"),
]

GENERAL_TASKS = [
    ("37*43", "Сколько будет 37*43? Ответ числом.", "1591"),
    ("15% от 240", "Сколько составляет 15% от 240? Ответ числом.", "36"),
    ("дни", "Сколько дней между 2024-02-28 и 2024-03-01? Ответ числом.", "2"),
    ("км", "5 км в метрах? Ответ числом.", "5000"),
    ("python", "Что выведет print(2**10)? Ответ числом.", "1024"),
    ("json", "Верни ровно JSON {\"a\": 1} без пояснений.", '{"a": 1}'),
    ("столица", "Столица Франции? Ответ одним словом.", "париж"),
    ("перевод", "Как по-русски cat? Ответ одним словом.", "кот"),
    ("сортировка", "Отсортируй по возрастанию: 9, 3, 7, 1. Ответ через запятую.", "1, 3, 7, 9"),
    ("логика", "Если все коты — животные, а Мурзик — кот, то Мурзик животное? Ответ да или нет.", "да"),
    ("чётность", "Число 7 чётное? Ответ да или нет.", "нет"),
    ("email", "Извлеки email из текста: 'пиши на abc@example.com или нет'. Ответ одним адресом.", "abc@example.com"),
    ("длина", "Сколько букв в слове программирование? Ответ числом.", "15"),
    ("код", "В тексте 'кодовое слово: КЕНГУРУ' назови кодовое слово. Ответ одним словом.", "кенгуру"),
]


HARD_TASKS = [   # weight 2 each: edge cases, classes, parsing, a bug-fix task
    ("lower_bound(a, x)", "Sorted list a (may have duplicates); return the first index with a[i] >= x, or len(a).",
     "def lower_bound(a, x):",
     "assert lower_bound([1,2,2,3],2)==1\nassert lower_bound([1,2,2,3],4)==4\nassert lower_bound([],1)==0"),
    ("edit_distance(a, b)", "Levenshtein distance between two strings.",
     "def edit_distance(a, b):",
     "assert edit_distance('kitten','sitting')==3\nassert edit_distance('','abc')==3\nassert edit_distance('a','a')==0"),
    ("topo_order(n, edges)", "Kahn topological order of n nodes; raise ValueError on a cycle.",
     "def topo_order(n, edges):",
     "import errno\nr=topo_order(3, [(0,1),(1,2)])\nassert sorted(r)==[0,1,2]\ntry:\n    topo_order(2, [(0,1),(1,0)])\n    raise AssertionError('cycle not detected')\nexcept ValueError:\n    pass"),
    ("LRU", "Class LRUCache(capacity) with get(key)->value or -1 and put(key,value); evict least recently used.",
     "class LRUCache:",
     "c=LRUCache(2); c.put(1,1); c.put(2,2); assert c.get(1)==1; c.put(3,3); assert c.get(2)==-1; assert c.get(1)==1"),
    ("csv_fields(line)", "Split one CSV line on commas honouring double quotes (\"\" is an escaped quote).",
     "def csv_fields(line):",
     "assert csv_fields('a,b')==['a','b']\nassert csv_fields('a,\"b,c\",d')==['a','b,c','d']\nassert csv_fields('\"x\"\"y\"')==['x\"y']"),
    ("merge_intervals(p)", "FIX the bug: merge overlapping [a,b] intervals into sorted, merged intervals.",
     "def merge_intervals(p):",
     "assert merge_intervals([[1,3],[2,6],[8,10]])==[[1,6],[8,10]]\nassert merge_intervals([[8,10],[1,3],[2,6]])==[[1,6],[8,10]]\nassert merge_intervals([[1,4],[2,3]])==[[1,4]]"),
]
HARD_BUG_PREFIX = ("Ниже код с ОШИБКОЙ — он не сортирует интервалы перед слиянием.\n"
                   "```python\ndef merge_intervals(p):\n    out=[]\n    for a,b in p:\n        if out and a<=out[-1][1]: out[-1][1]=max(out[-1][1],b)\n        else: out.append([a,b])\n    return out\n```\n")

JSON_TASK = ("Ответь РОВНО JSON-объектом с полями: name (строка), age (целое), tags (массив строк), "
             "без пояснений и без markdown. name=\"ann\", age=31, tags=[\"x\",\"y\"].")

SQL_TASK = ("Даны таблицы: users(id INTEGER, name TEXT), orders(id INTEGER, user_id INTEGER, total INTEGER). "
            "Верни ОДИН SQL-запрос: имена пользователей и сумму их заказов, только у кого сумма > 100, по убыванию суммы. "
            "Верни только SQL, без пояснений.")


def norm(s: str) -> str:
    s = s.strip().lower()
    s = re.sub(r"^ответ\s*[:"+chr(0xFF1A)+r"]\s*", "", s)
    s = re.sub(r"[`*_]", "", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip().rstrip(".")


def http_json(url: str, body: dict, timeout: float) -> dict:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def wait_health(port: int, proc: subprocess.Popen, timeout_s: float = 420) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        if proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(2)
    return False


def run_serve(exe: pathlib.Path, model: str, port: int, log: pathlib.Path, extra_env: dict) -> subprocess.Popen:
    import importlib.util
    p = pathlib.Path(__file__).with_name("serve_launcher_2026-11-19.py")
    spec = importlib.util.spec_from_file_location("serve_launcher", str(p))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.start(exe, model, port, log, env_extra=extra_env, att_mb=256, ctx=163840)


def stop(proc: subprocess.Popen) -> None:
    try:
        proc.terminate()
        proc.wait(timeout=30)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def ask(port: int, prompt: str, max_tokens: int, timeout: float) -> tuple[str, dict]:
    body = {"messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens, "temperature": 0}
    t0 = time.time()
    resp = http_json(f"http://127.0.0.1:{port}/v1/chat/completions", body, timeout)
    text = (resp.get("choices", [{}])[0].get("message", {}) or {}).get("content", "") or ""
    return text, {"seconds": round(time.time() - t0, 2), "usage": resp.get("usage"),
                  "finish": resp.get("choices", [{}])[0].get("finish_reason")}


def run_coder_case(port: int, fn: str, desc: str, stub: str, tests: str) -> bool:
    prompt = (f"Напиши Python-функцию {fn}. {desc}\nВерни ТОЛЬКО код в одном блоке ```python ...```, "
              f"без пояснений и без вызовов.")
    text, _ = ask(port, prompt, 700, 300)
    m = re.search(r"```(?:python)?\s*(.*?)```", text, re.S)
    code = m.group(1) if m else text
    code = code.strip().strip("`")
    if not code.strip():
        return False
    script = code + "\n\n" + tests + "\nprint('PASS')\n"
    with tempfile.TemporaryDirectory() as td:
        p = pathlib.Path(td) / "t.py"
        p.write_text(script, encoding="utf-8")
        try:
            r = subprocess.run([sys.executable, "-I", str(p)], capture_output=True, text=True, timeout=20)
        except subprocess.TimeoutExpired:
            return False
    return r.returncode == 0 and "PASS" in r.stdout


def run_general_case(port: int, tag: str, prompt: str, expected: str) -> bool:
    text, _ = ask(port, prompt + "\nОтветь одной строкой.", 900, 240)
    got = norm(text)
    exp = norm(expected)
    if tag == "json":
        try:
            return json.loads(text.strip()) == {"a": 1}
        except Exception:
            return False
    if tag == "сортировка":
        return re.sub(r"\s", "", got) == re.sub(r"\s", "", exp)
    return got == exp or got.startswith(exp + " ") or got.endswith(" " + exp)


def parse_speed(log_path: pathlib.Path) -> dict:
    txt = log_path.read_text(encoding="utf-8", errors="replace")
    best = {}
    for m in re.finditer(r"prompt (\d+) tokens = .*? in (\d+) ms \(([\d.]+) tok/s\), (\d+) generated in (\d+) ms \(([\d.]+) tok/s\)", txt):
        best = {"prompt_tokens": int(m.group(1)), "prefill_ms": int(m.group(2)), "pp": float(m.group(3)),
                "gen_tokens": int(m.group(4)), "gen_ms": int(m.group(5)), "tg": float(m.group(6))}
    return best


def d_copy(path: str) -> str:
    """A D: copy of a G: model (the transfer the report asks for), used instead of the HDD one."""
    p = pathlib.Path(path)
    cand = pathlib.Path(r"D:\Strata\models\general") / p.name
    return str(cand) if cand.is_file() else path


def run_json_case(port: int) -> bool:
    text, _ = ask(port, JSON_TASK, 900, 240)
    try:
        d = json.loads(text.strip())
    except Exception:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            return False
        try:
            d = json.loads(m.group(0))
        except Exception:
            return False
    return (isinstance(d, dict) and isinstance(d.get("name"), str) and isinstance(d.get("age"), int)
            and isinstance(d.get("tags"), list) and all(isinstance(x, str) for x in d["tags"]))


def run_sql_case(port: int) -> bool:
    import sqlite3
    text, _ = ask(port, SQL_TASK, 300, 120)
    m = re.search(r"```(?:sql)?\s*(.*?)```", text, re.S)
    q = (m.group(1) if m else text).strip().rstrip(";").strip()
    if not q.lower().startswith("select"):
        return False
    db = sqlite3.connect(":memory:")
    try:
        db.executescript("create table users(id integer, name text); create table orders(id integer, user_id integer, total integer);"
                         "insert into users values (1,'ann'),(2,'bob'),(3,'cat');"
                         "insert into orders values (1,1,60),(2,1,50),(3,2,30),(4,3,200);")
        rows = db.execute(q).fetchall()
    except Exception:
        return False
    finally:
        db.close()
    return rows == [("cat", 200), ("ann", 110)]


LANGS = None


def load_langs():
    import importlib.util
    p = pathlib.Path(__file__).with_name("coder_langs_2026-11-19.py")
    if not p.is_file():
        return None
    spec = importlib.util.spec_from_file_location("coder_langs", str(p))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def measure(model_key: str, exe: pathlib.Path, args) -> dict:
    path, group = MODELS[model_key]
    path = d_copy(path)
    if not pathlib.Path(path).is_file():
        return {"model": model_key, "rc": 1, "error": "нет файла"}
    if path.upper().startswith("G:"):
        return {"model": model_key, "rc": 4, "error": "модель на G: (HDD) — для замеров только D: SSD"}
    OUT.mkdir(parents=True, exist_ok=True)
    log = OUT / f"{args.tag}-{model_key}.log"
    rec = {"model": model_key, "group": group, "path": path, "banner": None, "speed": {}, "quality": {},
           "rc": 0, "log": str(log)}
    proc = run_serve(exe, path, args.port, log, {})
    try:
        if not wait_health(args.port, proc):
            rec.update({"rc": 2, "error": "serve не поднялся (/health)"})
            return rec
        txt = log.read_text(encoding="utf-8", errors="replace")
        for line in txt.splitlines():
            if "prompt experts on" in line:
                rec["banner"] = line.strip()
        if args.speed:
            master = pathlib.Path(args.master).read_text(encoding="utf-8", errors="replace")
            prompt = master[: args.speed_chars]
            pps, tgs = [], []
            for i in range(args.repeats):
                t0 = time.time()
                ask(args.port, prompt, args.speed_tokens, 3600)
                sp = parse_speed(log)
                # the last line of the log is this run's; the log is append-only inside one serve
                if sp:
                    pps.append(sp["pp"])
                    tgs.append(sp["tg"])
            rec["speed"] = {"pp_med": round(statistics.median(pps), 1) if pps else None,
                            "tg_med": round(statistics.median(tgs), 2) if tgs else None,
                            "runs": len(pps), "prompt_chars": len(prompt), "tokens": args.speed_tokens}
        if args.quality:
            if group == "coder":
                w_pass = w_total = 0
                detail = []
                for t in CODER_TASKS:
                    okk = run_coder_case(args.port, *t)
                    w_pass += int(okk); w_total += 1
                    detail.append([t[0], bool(okk), 1])
                for t in HARD_TASKS:
                    desc = t[1]
                    if "FIX the bug" in desc:
                        desc = HARD_BUG_PREFIX + "Верни ТОЛЬКО исправленную функцию в блоке ```python```."
                    okk = run_coder_case(args.port, t[0], desc, t[2], t[3])
                    w_pass += 2 * int(okk); w_total += 2
                    detail.append([t[0], bool(okk), 2])
                j = run_json_case(args.port); w_pass += 2 * int(j); w_total += 2; detail.append(["json", bool(j), 2])
                s = run_sql_case(args.port); w_pass += 3 * int(s); w_total += 3; detail.append(["sql", bool(s), 3])
                lng = LANGS.run(args.port, ask) if LANGS else None
                if lng and lng["total_w"]:
                    w_pass += lng["pass_w"]; w_total += lng["total_w"]
                    for t in lng["tasks"]:
                        if not t.get("skipped"):
                            detail.append([t["name"], bool(t.get("ok")), t["weight"]])
                rec["quality"] = {"pass": w_pass, "total": w_total,
                                  "rate": round(w_pass / w_total, 3) if w_total else 0.0,
                                  "detail": detail, "langs": lng["tasks"] if lng else None}
            else:
                ok = sum(run_general_case(args.port, *t) for t in GENERAL_TASKS)
                rec["quality"] = {"pass": ok, "total": len(GENERAL_TASKS), "rate": round(ok / len(GENERAL_TASKS), 3)}
    except Exception as e:
        rec.update({"rc": 3, "error": f"{type(e).__name__}: {e}"})
    finally:
        stop(proc)
    return rec


def report(rows: list, wq: float, ws: float, tag: str) -> pathlib.Path:
    lines = [f"# Leaderboard {tag}", ""]
    for group in ("coder", "general"):
        g = [r for r in rows if r.get("group") == group and r.get("rc") == 0]
        if not g:
            continue
        qmax = max((r["quality"].get("rate") or 0) for r in g) or 1.0
        pmax = max((r["speed"].get("pp_med") or 0) for r in g) or 1.0
        tmax = max((r["speed"].get("tg_med") or 0) for r in g) or 1.0
        for r in g:
            q = (r["quality"].get("rate") or 0) / qmax
            s = 0.5 * ((r["speed"].get("pp_med") or 0) / pmax) + 0.5 * ((r["speed"].get("tg_med") or 0) / tmax)
            r["combined"] = round(wq * q + ws * s, 3)
        g.sort(key=lambda r: -r["combined"])
        lines += [f"## {group}", "",
                  "| модель | качество | pp | tg | combined |",
                  "|---|---:|---:|---:|---:|"]
        for r in g:
            q = r["quality"]
            s = r["speed"]
            lines.append(f"| {r['model']} | {q.get('pass')}/{q.get('total')} | {s.get('pp_med')} | {s.get('tg_med')} | {r['combined']} |")
        pareto = [r for r in g if not any(
            (o["quality"].get("rate") or 0) >= (r["quality"].get("rate") or 0)
            and (o["speed"].get("pp_med") or 0) >= (r["speed"].get("pp_med") or 0)
            and (o["speed"].get("tg_med") or 0) >= (r["speed"].get("tg_med") or 0)
            and o is not r for o in g)]
        lines += ["", "Парето (качество/pp/tg): " + ", ".join(x["model"] for x in pareto), ""]
        lines += seat_plan(g, group)
    lines += ["Ограничения: 8 задач code и 14 задач general — предварительный отбор, не бенчмарк; "
              "разница 1/8 = 0.125. Скорость снята при фиксированных параметрах одного окна; "
              "сравнивать модели можно только в одной серии (дрейф состояния машины)."]
    skipped = [r for r in rows if r.get("rc") not in (0, None)]
    g_models = [k for k, (p, _) in MODELS.items() if p.upper().startswith("G:")]
    if skipped or g_models:
        lines += ["", "### Не измерены / перенос с HDD", "", "| модель | причина |", "|---|---|"]
        for r in skipped:
            lines.append(f"| {r['model']} | {r.get('error')} |")
        need = sum(size_of(MODELS[k][0]) for k in g_models)
        lines += ["", f"Модели на G: (HDD) не запускаются по правилу стенда; перенос на D: — {len(g_models)} шт., нужно {human(need)}.", "", "```"]
        for k in g_models:
            src = MODELS[k][0]
            lines.append(f'robocopy "{os.path.dirname(src)}" "D:\\Strata\\models\\general" "{os.path.basename(src)}" /J /NP /R:1 /W:1')
        lines += ["```", "После переноса: заменить путь модели на D: и запустить `--group general`."]
    out = OUT / f"{tag}-report.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


def human(n: float) -> str:
    for u in ("Б", "КиБ", "МиБ", "ГиБ"):
        if abs(n) < 1024 or u == "ГиБ":
            return f"{n:.1f} {u}"
        n /= 1024
    return f"{n:.1f} ГиБ"


def size_of(p: str) -> int:
    try:
        return os.path.getsize(p)
    except OSError:
        return 0


def seat_plan(g: list, group: str) -> list:
    """Best of the group stays; the rest are the SSD's release candidates.  Sizes and the D: space."""
    best = g[0]
    losers = g[1:]
    out = ["### Освобождение SSD", "",
           f"Оставить: **{best['model']}** (combined {best['combined']}).", "",
           "| кандидат | путь | размер | действие |", "|---|---|---:|---|"]
    for r in losers:
        out.append(f"| {r['model']} | `{r['path']}` | {human(size_of(r['path']))} | на HDD или удалить |")
    cand = sum(size_of(r["path"]) for r in losers)
    try:
        du = __import__("shutil").disk_usage("D:/")
        out += ["", f"Кандидаты освободят {human(cand)}; на D: свободно {human(du.free)} из {human(du.total)}."]
    except OSError:
        out += ["", f"Кандидаты освободят {human(cand)}."]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--group", choices=["coder", "general", "all"], default="coder",
                    help="default: coder first (the order the owner asked for)")
    ap.add_argument("--only", nargs="*", default=[])
    ap.add_argument("--speed", action="store_true")
    ap.add_argument("--quality", action="store_true")
    ap.add_argument("--both", action="store_true", help="speed + quality (default if neither)")
    ap.add_argument("--exe", default=r"F:\tmp\accel-0216\strata-q36.exe")
    ap.add_argument("--pin", default=r"F:\tmp\sync1622-build-strata\strata-q36.exe")
    ap.add_argument("--port", type=int, default=8191)
    ap.add_argument("--speed-chars", type=int, default=32000)
    ap.add_argument("--speed-tokens", type=int, default=128)
    ap.add_argument("--repeats", type=int, default=2)
    ap.add_argument("--master", default=r"E:\tmp\master.txt")
    ap.add_argument("--wq", type=float, default=0.7)
    ap.add_argument("--ws", type=float, default=0.3)
    ap.add_argument("--tag", default=time.strftime("%Y-%m-%d_%H%M"))
    a = ap.parse_args()
    global LANGS
    LANGS = load_langs()
    if not (a.speed or a.quality):
        a.speed = a.quality = True
    exe = pathlib.Path(a.exe)
    if not exe.is_file():
        print(f"нет exe: {exe} (сначала build_accel_0216 / pin)"); return 1
    keys = [k for k, (_, g) in MODELS.items() if a.group in ("all", g)]
    if a.only:
        keys = [k for k in keys if k in a.only]
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for k in keys:
        print(f"== {k} ==", flush=True)
        r = measure(k, exe, a)
        print(json.dumps({x: r.get(x) for x in ("rc", "speed", "quality", "banner", "error")}, ensure_ascii=False), flush=True)
        rows.append(r)
        (OUT / f"{a.tag}-raw.jsonl").open("a", encoding="utf-8").write(json.dumps(r, ensure_ascii=False) + "\n")
    ok = [r for r in rows if r.get("rc") == 0]
    if not ok:
        print("ни одна модель не измерена"); return 2
    out = report(rows, a.wq, a.ws, a.tag)
    print(f"report: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
