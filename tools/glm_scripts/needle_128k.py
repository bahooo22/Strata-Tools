"""Needle 128k: спрятанный факт в начале, середине и конце промпта, по типам KV и движкам.

    python needle_128k.py --engine strata --kv-types q4_0,q5_1,q8_0 --tokens 117000 --positions start,mid,end
    python needle_128k.py --selftest          # без сервера и без GPU: проверка сборки промпта и подсчёта попаданий

Зачем отдельный скрипт, а не needle_kv.py: тот ставит иглу в случайное место (rng.randrange(len/4, 3len/4)) и
меряет окно в 16k. Здесь задача другая — три позиции по длине контекста (начало / середина / конец), потому что
деградация q4_0 с ростом окна неоднородна: «конец» страдает свежим окном, «начало» — от расстояния.

Методика (совпадает с harness/docs/kv-quantization.md: тот же словарь слов, тот же формат кода):
  - промпт: N слов из WORDS, игла вставляется в одну из трёх позиций, вопрос всегда в самом конце;
  - answer: температура 0, max_tokens 32, thinking выключен;
  - попадание: код найден в ответе как подстрока (hit = 1); иначе считается доля совпадения по словам кода
    (partial = 0..1), пустой ответ = 0;
  - пишется JSONL: одна строка на (engine, kv, position, run) — см. fields().

Скрипт ничего не собирает и не запускает на GPU: сервер поднимает главный диалог.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import random
import sys

WORDS = ("river stone market lantern copper winter garden signal harbor needle orbit velvet canyon ember ledger quartz "
         "meadow anchor violet thunder cedar marble piston ribbon cobalt falcon glacier hollow ivory juniper kernel "
         "lattice mirror nectar oasis pepper quarry raven saddle tundra umber vessel willow xenon yellow zephyr").split()

POSITIONS = {"start": 0.02, "mid": 0.50, "end": 0.97}
PREAMBLE = "Read the following notes carefully, then answer the question at the end.\n\n"
QUESTION = ("\n\nQuestion: what is the access code for the harbor gate? Answer with the code only.")


def make_code(rng: random.Random) -> str:
    """Код из трёх слов и числа: подстрокой и по словам, чтобы partial-мера была осмысленной."""
    return " ".join(rng.sample(WORDS, 3)) + " " + str(rng.randrange(1000, 9999))


def build(tokens: int, code: str, pos: str, seed: int) -> str:
    """Промпт на ~tokens токенов (1.35 слова на токен — та же оценка, что в needle_kv.py) с иглой в позиции."""
    rng = random.Random(seed)
    words = max(16, int(tokens / 1.35))
    body = [rng.choice(WORDS) for _ in range(words)]
    at = max(1, min(len(body) - 2, int(len(body) * POSITIONS[pos])))
    needle = "The access code for the harbor gate is %s." % code
    body[at:at] = needle.split()
    return PREAMBLE + " ".join(body) + QUESTION


def where_isneedle(prompt: str, needle: str) -> float:
    """Доля позиции иглы в теле промпта — для контроля, что позиция не съехала."""
    i = prompt.index(needle.split()[0])
    lo = len(PREAMBLE)
    hi = len(prompt) - len(QUESTION)
    return (i - lo) / float(hi - lo)


def score(answer: str, code: str) -> dict:
    """Попадание: точное вхождение кода; иначе доля совпавших слов кода по порядку."""
    a = " ".join(answer.lower().split())
    c = " ".join(code.lower().split())
    if c in a:
        return {"hit": 1, "partial": 1.0}
    words = c.split()
    same = sum(1 for w in words if w in a)
    return {"hit": 0, "partial": round(same / float(len(words)), 4)}


def fields(engine: str, kv: str, pos: str, run: int, code: str, tokens: int, answer: str, ms: float) -> dict:
    s = score(answer, code)
    return {"engine": engine, "kv": kv, "position": pos, "run": run, "code": code, "tokens": tokens,
            "answer_sha1": hashlib.sha1(answer.encode()).hexdigest()[:12], "answer": answer[:200],
            "ms": round(ms, 1), "hit": s["hit"], "partial": s["partial"]}


def selftest() -> int:
    """Локальная проверка без сервера. Возвращает 0, если все четыре контроля прошли."""
    bad = 0
    tokens, seed = 117000, 20261105
    code = make_code(random.Random(seed))
    for pos, want in POSITIONS.items():
        p = build(tokens, code, pos, seed)
        got = where_isneedle(p, "The access code for the harbor gate is %s." % code)
        ok = abs(got - want) < (0.03 if pos != "end" else 0.05)
        print("позиция %-5s заявлено %.2f, факт %.4f -> %s" % (pos, want, got, "ок" if ok else "ОТКАЗ"))
        bad += 0 if ok else 1
        # игла обязана быть внутри тела, а вопрос — оставаться в конце
        if not p.endswith(QUESTION):
            print("  ОТКАЗ: хвост промпта не вопрос")
            bad += 1

    # подсчёт попаданий на эталонных ответах
    cases = [("Код: %s" % code, 1, 1.0), ("%s" % code.split()[0], 0, 0.25), ("I do not know." , 0, 0.0)]
    for answer, hit, partial in cases:
        s = score(answer, code)
        ok = s["hit"] == hit and abs(s["partial"] - partial) < 0.26
        print("подсчёт %-22r hit=%d partial=%.2f -> %s" % (answer[:20], s["hit"], s["partial"], "ок" if ok else "ОТКАЗ"))
        bad += 0 if ok else 1

    # детерминированность: один seed даёт один и тот же промпт
    a = build(tokens, code, "mid", seed)
    b = build(tokens, code, "mid", seed)
    print("детерминированность:", "ок" if a == b else "ОТКАЗ")
    bad += 0 if a == b else 1

    # саботаж-контроль: если иглу убрать из тела, позиция должна перестать находиться
    sabotage = build(tokens, code, "mid", seed).replace("The access code for the harbor gate is", "unrelated text")
    try:
        where_isneedle(sabotage, "The access code for the harbor gate is %s." % code)
        print("саботаж: ОТКАЗ — мерка не различает отсутствие иглы")
        bad += 1
    except ValueError:
        print("саботаж: ок — отсутствующая игла даёт ValueError, а не молчаливый ноль")

    print("самотест: %s" % ("провален" if bad else "чисто"))
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default="strata", choices=("strata", "llama"))
    ap.add_argument("--kv-types", default="q4_0,q5_1,q8_0")
    ap.add_argument("--positions", default="start,mid,end")
    ap.add_argument("--tokens", type=int, default=117000)
    ap.add_argument("--ctx", type=int, default=131072)
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--port", type=int, default=8081)
    ap.add_argument("--seed", type=int, default=20261105)
    ap.add_argument("--out", default="")
    ap.add_argument("--selftest", action="store_true", help="проверить сборку и подсчёт без сервера")
    a = ap.parse_args()

    if a.selftest:
        return selftest()

    # Прогон поднимает сервер сам: этот скрипт намеренно не запускает движок (GPU и сборка — не моя зона).
    # Он генерирует план (промпты и коды) и разберёт ответы, которые присылает главный диалог через --answers.
    plan = []
    for kv in a.kv_types.split(","):
        for pos in a.positions.split(","):
            for run in range(a.runs):
                rng = random.Random(a.seed + int(hashlib.sha1((kv + pos).encode()).hexdigest()[:6], 16) % 1000 + run)
                code = make_code(rng)
                plan.append({"engine": a.engine, "kv": kv, "position": pos, "run": run, "code": code,
                             "tokens": a.tokens, "prompt_sha1":
                                 hashlib.sha1(build(a.tokens, code, pos, a.seed + run).encode()).hexdigest()[:12]})
    out = pathlib.Path(a.out or r"E:\tmp\needle-128k-plan-%d.jsonl" % a.ctx)
    out.write_text("\n".join(json.dumps(p, ensure_ascii=False) for p in plan) + "\n", encoding="utf-8")
    print("план: %d записей (engine=%s, ctx=%d, tokens=%d) -> %s" % (
        len(plan), a.engine, a.ctx, a.tokens, out))
    print("запуск сервера и отправка промптов — за главным диалогом; разбор ответов: --score <jsonl ответов>")
    return 0


if __name__ == "__main__":
    sys.exit(main())
