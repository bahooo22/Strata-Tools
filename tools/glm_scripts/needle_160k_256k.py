"""Needle на окнах 160k/256k через живой serve (live_strata): план, HTTP-запросы, разбор, JSONL.

    # сервер уже поднят лончером (run_strata_super_160k.bat / _256k.bat), промпт строится в памяти
    python needle_160k_256k.py --cfg kat-iq4xs-160k --tokens 159000 --positions mid,end --runs 2 \
        --smoke --out E:/tmp/needle-160k.jsonl
    python needle_160k_256k.py --cfg kat-iq4xs-256k --tokens 255000 --positions mid,end --runs 2 \
        --smoke --out E:/tmp/needle-256k.jsonl
    python needle_160k_256k.py --cfg kat-iq4xs-160k --dry-run          # только план, без сети
    python needle_160k_256k.py --selftest                              # без сервера и GPU

Методика — та же, что needle_128k.py: словарь WORDS, код из трёх слов и числа, игла в mid/end,
вопрос в конце, temperature 0, thinking выключен. Попадание считается двумя метриками: `hit_full` —
весь код точной подстрокой, `hit_number` — число кода отдельным числом (границы цифр); `hit` — синоним
`hit_full`. Промпт 159k/255k токенов (~1.2 МБ текста) не идёт через командную строку: он генерируется
здесь и уходит HTTP-телом; сервер принимает до 256 МиБ (server.py:7481-7492), ids не нужны —
токенизация на сервере, фактическое число токенов смотрится в usage.prompt_tokens.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import random
import re
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import needle_128k as N  # noqa: E402  (тот же словарь, build/make_code/score)

ROOT_DEFAULT = r"C:\Projects\Strata-3060Ti"
CTX_SLACK = 8          # server.py:294: prompt + max_tokens + 8 <= context
POSITIONS = ("mid", "end")
END_POSITIONS = ("mid", "end90", "end")   # --report-end: mid-контроль, 0.90 и 0.97
N.POSITIONS.setdefault("end90", 0.90)


def load_cfg(cfg: str, root: str) -> dict:
    p = pathlib.Path(cfg)
    if not p.is_file():
        p = pathlib.Path(root) / "harness" / "config" / ("strata-%s.json" % cfg)
    if not p.is_file():
        raise ValueError("конфиг не найден: %s (искала и %s)" % (cfg, p))
    with open(p, "r", encoding="utf-8") as f:
        c = json.load(f)
    args = c.get("args") or []
    ctx = 0
    for i, a in enumerate(args):
        if a == "--max-context" and i + 1 < len(args):
            ctx = int(args[i + 1])
    return {"path": str(p), "slug": p.stem[len("strata-"):] if p.stem.startswith("strata-") else p.stem,
            "port": int(c.get("port") or 8090), "model": c.get("model_name") or p.stem,
            "ctx": ctx, "raw": c}


def check_fit(ctx: int, tokens: int, max_tokens: int) -> None:
    if ctx and tokens + max_tokens + CTX_SLACK > ctx:
        raise ValueError("промпт %d + max_tokens %d + %d > контекста %d: уменьшите --tokens"
                         % (tokens, max_tokens, CTX_SLACK, ctx))


def make_plan(tokens: int, positions, runs: int, seed: int) -> list:
    plan = []
    for pos in positions:
        if pos not in POSITIONS:
            raise ValueError("позиция %r: допустимы %s" % (pos, ", ".join(POSITIONS)))
        for run in range(runs):
            rng = random.Random(seed + 1000 * POSITIONS.index(pos) + run)
            code = N.make_code(rng)
            prompt = N.build(tokens, code, pos, seed + run)
            needle = "The access code for the harbor gate is %s." % code
            plan.append({"position": pos, "run": run, "code": code, "prompt": prompt,
                         "tokens": tokens, "frac": round(N.where_isneedle(prompt, needle), 4),
                         "prompt_sha1": hashlib.sha1(prompt.encode()).hexdigest()[:12]})
    return plan


def make_end_plan(tokens: int, series: str, runs: int, seed: int) -> list:
    """Серия --report-end: один код на реплику, один и тот же во всех позициях; mid — только реплика 0."""
    plan = []
    for rep in range(runs):
        rng = random.Random(seed + rep)
        code = N.make_code(rng)
        for pos in ("end", "end90"):
            prompt = N.build(tokens, code, pos, seed + rep)
            needle = "The access code for the harbor gate is %s." % code
            plan.append({"series": series, "position": pos, "run": rep, "replicate": rep,
                         "pos_frac": N.POSITIONS[pos], "code": code, "prompt": prompt, "tokens": tokens,
                         "frac": round(N.where_isneedle(prompt, needle), 4),
                         "prompt_sha1": hashlib.sha1(prompt.encode()).hexdigest()[:12]})
        if rep == 0:
            prompt = N.build(tokens, code, "mid", seed)
            needle = "The access code for the harbor gate is %s." % code
            plan.append({"series": series, "position": "mid", "run": 0, "replicate": 0,
                         "pos_frac": N.POSITIONS["mid"], "code": code, "prompt": prompt, "tokens": tokens,
                         "frac": round(N.where_isneedle(prompt, needle), 4),
                         "prompt_sha1": hashlib.sha1(prompt.encode()).hexdigest()[:12]})
    return plan


def parse_answer(obj: dict) -> dict:
    msg = ((obj.get("choices") or [{}])[0].get("message") or {})
    content = msg.get("content") or ""
    reasoning = msg.get("reasoning_content") or ""
    usage = obj.get("usage") or {}
    return {"content": content, "reasoning": reasoning,
            "prompt_tokens": usage.get("prompt_tokens"),
            "finish": (obj.get("choices") or [{}])[0].get("finish_reason")}


def code_number_of(code: str) -> str:
    nums = re.findall(r"\d+", code or "")
    return nums[-1] if nums else ""


def has_number(answer: str, number: str) -> bool:
    if not number:
        return False
    a = " ".join((answer or "").lower().split())
    return re.search(r"(?<!\d)%s(?!\d)" % re.escape(number.lower()), a) is not None


def score_metrics(answer: str, code: str) -> dict:
    """hit_full — весь код подстрокой; hit_number — число кода отдельным числом (17542 не равно 7542)."""
    a = " ".join((answer or "").lower().split())
    c = " ".join((code or "").lower().split())
    num = code_number_of(code)
    full = 1 if c and c in a else 0
    number = 1 if (full or has_number(a, num)) else 0
    base = N.score(answer, code)   # partial — прежняя доля слов, для совместимости с needle_128k
    kind = "none" if not a else ("full" if full else ("number" if number else "none"))
    return {"hit_full": full, "hit_number": number, "partial": base["partial"],
            "code_number": num, "answer_kind": kind, "hit": full}


def normalize_record(rec: dict) -> dict:
    """Старые записи без новых полей читаются как hit: hit_full=hit, hit_number выводится из ответа."""
    out = dict(rec)
    num = out.get("code_number") or code_number_of(out.get("code", ""))
    out["code_number"] = num
    if "hit_full" not in out:
        out["hit_full"] = int(out.get("hit", 0))
    if "hit_number" not in out:
        out["hit_number"] = 1 if has_number(out.get("answer", ""), num) else int(out["hit_full"])
    if "answer_kind" not in out:
        a = " ".join((out.get("answer") or "").lower().split())
        out["answer_kind"] = "none" if not a else ("full" if out["hit_full"] else ("number" if out["hit_number"] else "none"))
    out["hit"] = out["hit_full"]
    return out


def read_jsonl(path) -> list:
    with open(path, "r", encoding="utf-8") as f:
        return [normalize_record(json.loads(x)) for x in f.read().splitlines() if x.strip()]


def summarize_files(paths: list) -> int:
    """Сводка по JSONL: full/number по файлу и позициям; старые записи нормализуются на лету."""
    rc = 0
    print("%-28s %3s %5s %7s %10s %10s %6s %7s" % (
        "файл", "N", "full", "number", "mid f/n", "end f/n", "норм.", "ошибки"))
    for path in paths:
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = [json.loads(x) for x in f.read().splitlines() if x.strip()]
        except (OSError, ValueError) as e:
            print("%-28s ОШИБКА: %s" % (pathlib.Path(path).name, e))
            rc = 2
            continue
        recs = [normalize_record(r) for r in raw]
        n = len(recs)
        full = sum(r["hit_full"] for r in recs)
        number = sum(r["hit_number"] for r in recs)
        norm = sum(1 for r in raw if "hit_full" not in r)
        errs = sum(1 for r in recs if r.get("error"))
        pos = {}
        for r in recs:
            p = r.get("position", "?")
            d = pos.setdefault(p, [0, 0, 0])
            d[0] += 1
            d[1] += r["hit_full"]
            d[2] += r["hit_number"]

        def fn(p):
            d = pos.get(p)
            return "%d/%d" % (d[1], d[2]) if d else "—"
        print("%-28s %3d %5d %7d %10s %10s %6d %7d" % (
            pathlib.Path(path).name, n, full, number, fn("mid"), fn("end"), norm, errs))
        for p in sorted(set(pos) - {"mid", "end"}):
            d = pos[p]
            print("   %-24s %3d %5d %7d" % (p, d[0], d[1], d[2]))
    return rc


def http_json(url: str, body: dict | None, timeout: float):
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"} if data else {})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # localhost: без прокси из окружения
    with opener.open(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def health(port: int, timeout: float = 10.0) -> bool:
    try:
        http_json("http://127.0.0.1:%d/health" % port, None, timeout)
        return True
    except Exception:
        return False


def chat(port: int, model: str, prompt: str, max_tokens: int, timeout: float) -> dict:
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens,
            "temperature": 0, "stream": False, "chat_template_kwargs": {"enable_thinking": False}}
    return http_json("http://127.0.0.1:%d/v1/chat/completions" % port, body, timeout)


def run_one(port: int, model: str, item: dict, max_tokens: int, timeout: float) -> dict:
    t0 = time.time()
    try:
        obj = chat(port, model, item["prompt"], max_tokens, timeout)
        a = parse_answer(obj)
        ans = a["content"] or a["reasoning"]
        s = score_metrics(ans, item["code"])
        rec = {"position": item["position"], "run": item["run"], "code": item["code"],
               "series": item.get("series"), "replicate": item.get("replicate", item["run"]),
               "pos_frac": item.get("pos_frac"),
               "tokens": item["tokens"], "frac": item["frac"], "prompt_sha1": item["prompt_sha1"],
               "prompt_tokens": a["prompt_tokens"], "finish": a["finish"],
               "answer": ans[:400], "answer_sha1": hashlib.sha1(ans.encode()).hexdigest()[:12],
               "ms": round((time.time() - t0) * 1000.0, 1), "hit_full": s["hit_full"], "hit_number": s["hit_number"],
               "partial": s["partial"], "code_number": s["code_number"], "answer_kind": s["answer_kind"],
               "hit": s["hit"], "error": None}
    except Exception as e:   # timeout/HTTP: прогон не падает, запись остаётся с error
        rec = {"position": item["position"], "run": item["run"], "code": item["code"],
               "series": item.get("series"), "replicate": item.get("replicate", item["run"]),
               "pos_frac": item.get("pos_frac"),
               "tokens": item["tokens"], "frac": item["frac"], "prompt_sha1": item["prompt_sha1"],
               "prompt_tokens": None, "finish": None, "answer": "", "answer_sha1": "",
               "ms": round((time.time() - t0) * 1000.0, 1), "hit_full": 0, "hit_number": 0,
               "partial": 0.0, "code_number": code_number_of(item["code"]), "answer_kind": "none",
               "hit": 0, "error": "%s: %s" % (type(e).__name__, e)}
    return rec


def print_end_report(series: str, recs: list) -> int:
    """Повторяемость: full_k/K и number_k/K по позициям; ошибки исключаются из K."""
    print("END-REPEAT %s" % series)
    bad = 0
    for pos in END_POSITIONS:
        rs = [r for r in recs if r.get("position") == pos]
        valid = [r for r in rs if not r.get("error")]
        k = len(valid)
        full = sum(r["hit_full"] for r in valid)
        number = sum(r["hit_number"] for r in valid)
        kinds = {}
        for r in valid:
            kinds[r["answer_kind"]] = kinds.get(r["answer_kind"], 0) + 1
        print("  %-5s K=%d full=%d/%d number=%d/%d errors=%d kinds=%s" % (
            pos, k, full, k, number, k, len(rs) - k, kinds))
        if len(rs) - k:
            bad = 1
        if pos == "mid" and (k < 1 or full < 1):
            bad = 1
    return bad


def selftest() -> int:
    import tempfile
    bad = 0
    # 1) конфиг и дефолт токенов (ctx - 4096)
    with tempfile.TemporaryDirectory() as td:
        p = pathlib.Path(td) / "strata-kat-iq4xs-160k.json"
        p.write_text(json.dumps({"port": 8090, "model_name": "kat-iq4xs-160k",
                                 "args": ["--native", "m", "--max-context", "163840"]}), encoding="utf-8")
        c = load_cfg(str(p), td)
        ok = c["port"] == 8090 and c["ctx"] == 163840 and c["model"] == "kat-iq4xs-160k"
        print("конфиг: порт %d, ctx %d, токенов по умолчанию %d -> %s" % (
            c["port"], c["ctx"], c["ctx"] - 4096, "ок" if ok else "ОТКАЗ"))
        bad += 0 if ok else 1
        for ctx, tok in ((163840, 159000), (262144, 255000)):
            check_fit(ctx, tok, 64)
        try:
            check_fit(163840, 165000, 64)
            print("ОТКАЗ: промпт за контекстом не пойман")
            bad += 1
        except ValueError:
            print("контекст: промпт 165000 при ctx 163840 отбит -> ок")
    # 2) план: позиции и детерминированность
    plan = make_plan(4000, ("mid", "end"), 2, 20261107)
    ok = len(plan) == 4 and plan == make_plan(4000, ("mid", "end"), 2, 20261107)
    print("план: %d записей, детерминирован -> %s" % (len(plan), "ок" if ok else "ОТКАЗ"))
    bad += 0 if ok else 1
    # 2b) report-end: 3 реплики × (end+end90) + mid-контроль; код один на реплику
    rp = make_end_plan(4000, "series", 3, 20261107)
    ok = len(rp) == 7
    for rep in range(3):
        codes = {it["code"] for it in rp if it["replicate"] == rep and it["position"] in ("end", "end90")}
        ok = ok and len(codes) == 1
    mid = [it for it in rp if it["position"] == "mid"]
    end0 = [it for it in rp if it["position"] == "end" and it["replicate"] == 0]
    ok = ok and len(mid) == 1 and mid[0]["replicate"] == 0 and end0 and mid[0]["code"] == end0[0]["code"]
    ok = ok and abs(mid[0]["frac"] - 0.50) < 0.03
    ok = ok and all(abs(it["frac"] - 0.90) < 0.03 for it in rp if it["position"] == "end90")
    print("report-end: 7 записей, код один на реплику, mid=rep0 -> %s" % ("ок" if ok else "ОТКАЗ"))
    bad += 0 if ok else 1
    for pos, want in (("mid", 0.50), ("end", 0.97)):
        it = [x for x in plan if x["position"] == pos][0]
        ok = abs(it["frac"] - want) < (0.03 if pos != "end" else 0.05)
        print("  позиция %-3s заявлено %.2f, факт %.4f -> %s" % (pos, want, it["frac"], "ок" if ok else "ОТКАЗ"))
        bad += 0 if ok else 1
    # 3) разбор ответа
    ans = ("The access code for the harbor gate is %s." % plan[0]["code"])
    rec = {"choices": [{"message": {"content": ans}, "finish_reason": "stop"}],
           "usage": {"prompt_tokens": 123}}
    a = parse_answer(rec)
    ok = a["content"] == ans and a["prompt_tokens"] == 123
    print("разбор: content и usage -> %s" % ("ок" if ok else "ОТКАЗ"))
    bad += 0 if ok else 1
    reason = {"choices": [{"message": {"content": "", "reasoning_content": ans}}], "usage": {}}
    ok = parse_answer(reason)["content"] == "" and parse_answer(reason)["reasoning"] == ans
    print("разбор: пустой content, ответ в reasoning -> %s" % ("ок" if ok else "ОТКАЗ"))
    bad += 0 if ok else 1
    # 4) метрики: полный код, только число, другое число, пусто, 17542 != 7542
    code = "market river signal 7542"
    cases = [
        ("The access code is market river signal 7542.", 1, 1, 1.0, "full"),
        ("7542", 0, 1, 0.25, "number"),
        ("9999", 0, 0, 0.0, "none"),
        ("", 0, 0, 0.0, "none"),
        ("17542", 0, 0, None, "none"),
    ]
    for answer, full, number, partial, kind in cases:
        s = score_metrics(answer, code)
        ok = (s["hit_full"] == full and s["hit_number"] == number and s["answer_kind"] == kind
              and s["hit"] == full and s["code_number"] == "7542")
        if partial is not None:
            ok = ok and abs(s["partial"] - partial) < 0.01
        print("  metrics %-38r full=%d number=%d partial=%.2f kind=%-6s -> %s" % (
            answer[:38], s["hit_full"], s["hit_number"], s["partial"], s["answer_kind"], "ок" if ok else "ОТКАЗ"))
        bad += 0 if ok else 1
    # 5) JSONL: новые поля и старые записи без полей (читаются как hit)
    with tempfile.TemporaryDirectory() as td:
        out = pathlib.Path(td) / "r.jsonl"
        recs = [
            {"position": "mid", "run": 0, "code": code, "answer": code, "hit_full": 1, "hit_number": 1,
             "partial": 1.0, "code_number": "7542", "answer_kind": "full"},
            {"position": "end", "run": 1, "code": code, "answer": "7542", "hit_full": 0, "hit_number": 1,
             "partial": 0.25, "code_number": "7542", "answer_kind": "number"},
        ]
        out.write_text("\n".join(json.dumps(r) for r in recs) + "\n", encoding="utf-8")
        got = read_jsonl(out)
        ok = len(got) == 2 and got[0]["hit_full"] == 1 and got[1]["hit_number"] == 1 and got[1]["hit"] == 0
        print("jsonl: новые поля и чтение -> %s" % ("ок" if ok else "ОТКАЗ"))
        bad += 0 if ok else 1
        oldp = pathlib.Path(td) / "old.jsonl"
        old = [{"position": "mid", "run": 0, "code": code, "answer": code, "hit": 1},
               {"position": "end", "run": 1, "code": code, "answer": "7542", "hit": 0}]
        oldp.write_text("\n".join(json.dumps(r) for r in old) + "\n", encoding="utf-8")
        got = read_jsonl(oldp)
        ok = (got[0]["hit_full"] == 1 and got[0]["hit_number"] == 1 and got[0]["answer_kind"] == "full"
              and got[1]["hit_full"] == 0 and got[1]["hit_number"] == 1 and got[1]["answer_kind"] == "number")
        print("jsonl: старые записи без полей -> %s" % ("ок" if ok else "ОТКАЗ"))
        bad += 0 if ok else 1
    print("самотест: %s" % ("провален" if bad else "чисто"))
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cfg", default="kat-iq4xs-160k", help="slug или путь к JSON harness")
    ap.add_argument("--root", default=ROOT_DEFAULT)
    ap.add_argument("--port", type=int, default=0, help="переопределить порт из конфига")
    ap.add_argument("--tokens", type=int, default=0, help="токенов в промпте (0: ctx - 4096)")
    ap.add_argument("--positions", default="mid,end")
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--max-tokens", type=int, default=64)
    ap.add_argument("--timeout", type=float, default=5400.0, help="секунд на запрос (TTFT 160k/256k — до ~20 мин)")
    ap.add_argument("--seed", type=int, default=20261107)
    ap.add_argument("--out", default="")
    ap.add_argument("--smoke", action="store_true", help="короткий запрос до needle (загрузка модели, проверка сервера)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--summary", nargs="+", default=None, help="сводка по JSONL: full/number по файлам и позициям")
    ap.add_argument("--report-end", action="store_true",
                    help="серия повторяемости: end 0.97 и end90 0.90 по 3 прогона + mid-контроль")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.summary:
        return summarize_files(a.summary)
    report = a.report_end
    try:
        c = load_cfg(a.cfg, a.root)
    except (OSError, ValueError) as e:
        print("конфиг: %s" % e)
        return 2
    port = a.port or c["port"]
    tokens = a.tokens or max(1, c["ctx"] - 4096)
    try:
        check_fit(c["ctx"], tokens, a.max_tokens)
        if report:
            plan = make_end_plan(tokens, c["slug"], max(3, a.runs), a.seed)
        else:
            plan = make_plan(tokens, [p for p in a.positions.split(",") if p], a.runs, a.seed)
    except ValueError as e:
        print("план: %s" % e)
        return 2
    print("конфиг %s: порт %d, модель %s, ctx %d, токенов %d, max_tokens %d%s" % (
        c["path"], port, c["model"], c["ctx"], tokens, a.max_tokens, ", серия report-end" if report else ""))
    for it in plan:
        print("  %-3s run %d: код %r, игла на %.3f, sha %s" % (it["position"], it["run"], it["code"],
                                                              it["frac"], it["prompt_sha1"]))
    if a.dry_run:
        print("dry-run: запросы не отправлялись")
        return 0
    if not health(port):
        print("сервер на порту %d не отвечает: поднимите run_strata_super_160k.bat (8090) / "
              "run_strata_super_256k.bat (8091) и повторите" % port)
        return 2
    if a.smoke:
        t0 = time.time()
        try:
            obj = chat(port, c["model"], "Reply with the word ready.", 8, min(a.timeout, 1800.0))
            ans = parse_answer(obj)
            print("smoke: %.0f мс, ответ %r, prompt_tokens %s" % ((time.time() - t0) * 1000.0,
                                                                 (ans["content"] or ans["reasoning"])[:80],
                                                                 ans["prompt_tokens"]))
        except Exception as e:
            print("smoke провален: %s: %s" % (type(e).__name__, e))
            return 2
    out = pathlib.Path(a.out) if a.out else pathlib.Path(
        r"E:\tmp\needle-%s%s.jsonl" % ("end-" if report else "", pathlib.Path(c["path"]).stem))
    full_hits = 0
    number_hits = 0
    errors = 0
    recs = []
    with out.open("w", encoding="utf-8") as f:
        for it in plan:
            rec = run_one(port, c["model"], it, a.max_tokens, a.timeout)
            recs.append(rec)
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            full_hits += rec["hit_full"]
            number_hits += rec["hit_number"]
            errors += 0 if rec["error"] is None else 1
            print("%-5s run %d: full=%d number=%d partial=%.2f kind=%s prompt_tokens=%s %.1f с %s" % (
                rec["position"], rec["run"], rec["hit_full"], rec["hit_number"], rec["partial"],
                rec["answer_kind"], rec["prompt_tokens"], rec["ms"] / 1000.0,
                ("ОШИБКА " + rec["error"]) if rec["error"] else ""))
            if rec["error"] is None and rec["hit_full"] == 0:
                print("     ответ: %r" % rec["answer"][:160])
    print("ИТОГ: full=%d/%d, number=%d/%d, ошибок %d -> %s" % (
        full_hits, len(plan), number_hits, len(plan), errors, out))
    if report:
        return 0 if print_end_report(c["slug"], recs) == 0 else 1
    return 0 if full_hits == len(plan) else 1


if __name__ == "__main__":
    sys.exit(main())
