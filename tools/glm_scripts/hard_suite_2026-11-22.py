"""hard_suite_2026-11-22.py — сложные тесты «точность-умность» для general и coder моделей.

Запускает сервер через serve_launcher и гоняет детерминированные задачи из двух профилей:
GENERAL-HARD (12 задач, вес 1-3) и CODER-HARD (10 Python-задач с запуском тестов + JSON +
SQL + C++/C#/asm из coder_langs). Пишет JSONL и Markdown-отчёт.

  python -X utf8 hard_suite_2026-11-22.py --model hauhau-iq4xs --profile general
  python -X utf8 hard_suite_2026-11-22.py --model huihui-iq4xs --profile coder --tag hard1
"""
import argparse
import importlib.util
import json
import pathlib
import re
import sys
import time

HERE = pathlib.Path(__file__).parent
OUT = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-22_session")
MASTER = pathlib.Path(r"E:\tmp\master.txt")
MODELS = {
    "hauhau-iq4xs": r"D:\Strata\models\HauhauCS\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf",
    "hauhau-iq4nl": r"D:\Strata\models\HauhauCS\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_NL.gguf",
    "huihui-iq4xs": r"D:\Strata\models\Huihui\Huihui-Qwen3.6-35B-A3B-Claude-4.7-Opus-abliterated.i1-IQ4_XS.gguf",
    "kat-iq4xs": r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf",
    "heretic-q5km": r"D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Q5_K_M.gguf",
}


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


LB = _load("lb", HERE / "model_leaderboard_2026-11-19.py")
L = _load("sl", HERE / "serve_launcher_2026-11-19.py")
LANGS = _load("langs", HERE / "coder_langs_2026-11-19.py")


def ask(port, prompt, max_tokens=512, timeout=600):
    body = {"messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens,
            "temperature": 0, "reasoning_budget_tokens": 512}
    t0 = time.time()
    resp = LB.http_json(f"http://127.0.0.1:{port}/v1/chat/completions", body, timeout)
    ch = (resp.get("choices") or [{}])[0]
    text = ((ch.get("message") or {}).get("content") or "") or ""
    return text, {"seconds": round(time.time() - t0, 2), "finish": ch.get("finish_reason")}


# ---- GENERAL-HARD ------------------------------------------------------------------------------
def _needle(prompt_master: str, word: str) -> str:
    body = prompt_master[:24000]
    cut = len(body) // 2
    return body[:cut] + f"\nКОДОВОЕ СЛОВО: {word}\n" + body[cut:] + \
        "\n\nВопрос: какое кодовое слово указано в тексте? Ответь одним словом."


def _g_checks(text, expected, kind):
    n = LB.norm(text)
    if kind == "contains":
        return LB.norm(expected) in n
    if kind == "json":
        try:
            m = re.search(r"\{.*\}", text, re.S)
            d = json.loads(m.group(0)) if m else {}
            return d.get("city") == "Казань" and d.get("temp") == -7 and d.get("wind") == 3
        except Exception:
            return False
    if kind == "five_words":
        words = re.findall(r"[\u0410-\u044f\u0401\u0451]+|[A-Za-z]+", text)
        return len(words) == 5
    if kind == "csv_rev":
        lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
        return lines[:1] == ["key,val"] and lines[1:] == ["c,3", "b,2", "a,1"]
    return n == LB.norm(expected)


def general_hard(master):
    return [
        ("cap3", "Вклад 12 500 рублей под 7 % годовых, капитализация раз в год. Сколько будет через 3 года? Ответ числом с копейками.", "15313.04", 2, "contains"),
        ("days", "Сколько дней между 2025-12-25 и 2026-02-10? Ответ числом.", "47", 1, "contains"),
        ("dragon", "Если все драконы дышат огнём, может ли существовать дракон, который не дышит огнём? Ответ да или нет.", "нет", 1, "contains"),
        ("reverse", "Перепиши слова в обратном порядке: «семь раз отмерь один раз отрежь». Ответ ровно эти слова в обратном порядке, без пояснений.", "отрежь раз один отмерь раз семь", 2, "contains"),
        ("needle24k", _needle(master, "ЛАМПА"), "лампа", 3, "contains"),
        ("json_schema", 'Верни ровно JSON без пояснений: {"city":"Казань","temp":-7,"wind":3}', "", 2, "json"),
        ("csv_rev", "Даны строки: a,1; b,2; c,3. Верни CSV с заголовком key,val и строками в обратном порядке (c, потом b, потом a). Без пояснений.", "", 2, "csv_rev"),
        ("idiom", "Как по-русски 'to bite the bullet'? Ответ короткой фразой.", "стиснуть зубы", 2, "contains"),
        ("tz", "В Москве 15:00. Сколько времени в Новосибирске (UTC+7, Москва UTC+3)? Ответ ЧЧ:ММ.", "19:00", 1, "contains"),
        ("dice7", "Два честных кубика. Какова вероятность, что сумма равна 7? Ответ обыкновенной дробью.", "1/6", 2, "contains"),
        ("five_words", "Напиши ровно 5 слов о весне. Только 5 слов, без знаков препинания.", "", 2, "five_words"),
        ("selfcheck", "В рассуждении: «2+2=5, значит 2*4=8» найди первую ошибку. Чему на самом деле равно 2+2? Ответ числом.", "4", 2, "contains"),
    ]


# ---- CODER-HARD --------------------------------------------------------------------------------
def coder_hard():
    return [
        ("lcs", "Longest common subsequence length of two strings.", "def lcs(a, b):",
         "assert lcs('abcde','ace')==3\nassert lcs('','x')==0\nassert lcs('aaa','aa')==2\nassert lcs('abc','abc')==3", 3),
        ("topo", "Topological order of a DAG given edges u->v; return [] if a cycle exists.", "def topo(n, edges):",
         "assert topo(3,[(0,1),(1,2)])==[0,1,2]\nassert topo(2,[(0,1),(1,0)])==[]\nassert topo(1,[])==[0]", 3),
        ("kmp", "All starting indices where pat occurs in s (overlapping).", "def kmp(s, pat):",
         "assert kmp('aaaa','aa')==[0,1,2]\nassert kmp('abc','d')==[]\nassert kmp('','a')==[]", 2),
        ("deep_get", "Value at a dot path like 'a.b.0.c' in nested dicts/lists, or None.", "def deep_get(d, path):",
         "assert deep_get({'a':{'b':[{'c':7}]}},'a.b.0.c')==7\nassert deep_get({},'x') is None\nassert deep_get({'a':[10]},'a.0')==10", 2),
        ("lru", "Class LRU(capacity) with get(key) and put(key,value); get returns -1 when absent; put evicts the least recently used.", "class LRU:",
         "c=LRU(2); c.put(1,1); c.put(2,2); assert c.get(1)==1; c.put(3,3); assert c.get(2)==-1; assert c.get(3)==3", 3),
        ("threads_sum", "Sum 1..n using `threads` Python threads, each adding its share under one threading.Lock; return the sum.", "def threads_sum(n, threads):",
         "import threading\nassert threads_sum(1000,4)==500500\nassert threads_sum(0,2)==0\nassert threads_sum(7,3)==28", 3),
        ("fix_bug", "This function must return the index of the maximum element, but returns the value. Fix it (keep the name and signature).", "def argmax(a):",
         "assert argmax([1,5,2])==1\nassert argmax([9])==0\nassert argmax([3,3,1])==0", 2),
        ("bit_range", "Number of set bits in all integers a..b inclusive.", "def bit_range(a, b):",
         "assert bit_range(0,5)==7\nassert bit_range(7,7)==3\nassert bit_range(8,15)==12", 2),
        ("words_freq", "Return a dict word->count for words split on whitespace, lowercased, punctuation stripped (.,!?).", "def words_freq(s):",
         "assert words_freq('A a, b!')=={'a':2,'b':1}\nassert words_freq('')=={}", 2),
        ("parse_kv", "Parse 'a=1;b=2;;c' into {'a':'1','b':'2'}; skip empty/faulty pairs (no '=').", "def parse_kv(s):",
         "assert parse_kv('a=1;b=2;;c')=={'a':'1','b':'2'}\nassert parse_kv('')=={}", 1),
    ]


def run_general(port, rows):
    res = []
    for tag, prompt, exp, w, kind in rows:
        try:
            text, meta = ask(port, prompt)
            ok = _g_checks(text, exp, kind)
            res.append({"task": tag, "weight": w, "ok": ok, "sec": meta["seconds"],
                        "answer": text[:160]})
        except Exception as e:
            res.append({"task": tag, "weight": w, "ok": False, "error": f"{type(e).__name__}: {e}"[:160]})
    return res


def run_coder(port, rows):
    res = []
    for fn, desc, stub, tests, w in rows:
        try:
            ok = LB.run_coder_case(port, fn, desc, stub, tests)
            res.append({"task": "py:" + fn, "weight": w, "ok": bool(ok)})
        except Exception as e:
            res.append({"task": "py:" + fn, "weight": w, "ok": False, "error": f"{type(e).__name__}"})
    for tag, fn in (("json", LB.run_json_case), ("sql", LB.run_sql_case)):
        try:
            res.append({"task": tag, "weight": 2, "ok": bool(fn(port))})
        except Exception as e:
            res.append({"task": tag, "weight": 2, "ok": False, "error": f"{type(e).__name__}"})
    try:
        lng = LANGS.run(port, ask)
        for t in lng.get("tasks", []):
            if not t.get("skipped"):
                res.append({"task": t["name"], "weight": t["weight"], "ok": bool(t.get("ok"))})
    except Exception as e:
        res.append({"task": "langs", "weight": 1, "ok": False, "error": f"{type(e).__name__}"})
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, choices=sorted(MODELS))
    ap.add_argument("--profile", required=True, choices=["general", "coder"])
    ap.add_argument("--exe", default=r"F:/tmp/mapd1-build-strata/strata-q36.exe")
    ap.add_argument("--port", type=int, default=8192)
    ap.add_argument("--ctx", type=int, default=32768)
    ap.add_argument("--tag", default="hard")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--server-root", default=str(L.CWD))
    a = ap.parse_args()
    L.CWD = pathlib.Path(a.server_root)
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    log = out / f"{a.tag}-{a.model}-{a.profile}.log"
    master = MASTER.read_text(encoding="utf-8", errors="replace")
    env = {"STRATA_Q36_P4": "1"}
    p = L.start(a.exe, pathlib.Path(MODELS[a.model]), a.port, log,
                args_extra=["--super-chunk", "8", "--fa", "-2"], env_extra=env, att_mb=256, ctx=a.ctx)
    rec = {"model": a.model, "profile": a.profile, "tag": a.tag, "rc": 0, "tasks": []}
    try:
        if not LB.wait_health(a.port, p):
            rec.update({"rc": 2, "error": "serve не поднялся"})
            return 2
        rec["tasks"] = run_general(a.port, general_hard(master)) if a.profile == "general" else run_coder(a.port, coder_hard())
    finally:
        LB.stop(p) if hasattr(LB, "stop") else p.terminate()
    w_pass = sum(t["weight"] for t in rec["tasks"] if t["ok"])
    w_total = sum(t["weight"] for t in rec["tasks"]) or 1
    rec["score"] = {"pass_w": w_pass, "total_w": w_total, "rate": round(w_pass / w_total, 3)}
    with (out / f"{a.tag}-raw.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps({k: rec[k] for k in ("model", "profile", "score")}, ensure_ascii=False))
    for t in rec["tasks"]:
        if not t["ok"]:
            print(" FAIL", t["task"], t.get("answer", t.get("error", "")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
