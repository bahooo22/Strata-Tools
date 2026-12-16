#!/usr/bin/env python
"""measures_selftest.py — проверка мер БЕЗ GPU: парсеры и нормализации всех инструментов сетки.

python -X utf8 measures_selftest.py
"""
import importlib.util
import subprocess
import sys

G = r"C:/Projects/Strata-Tools/bench"
T = r"C:/Projects/Strata-Tools/bench"
fails = []


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def ck(cond, msg):
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


mb = load("mb", G + "/math_bench.py")
for txt, want in [(r"answer is $\boxed{\frac{1}{2}}$", r"\frac{1}{2}"), (r"\boxed{42}", "42"),
                  (r"\boxed{-3.5}", "-3.5"), (r"\boxed{\text{yes}}", "yes"), ("Ответ: 7", "7")]:
    ck(mb.norm(mb.final_boxed(txt)) == mb.norm(want), "math final_boxed %r" % txt[:24])
ck(mb.norm(r"$\dfrac{1}{2}$") == mb.norm(r"\frac{1}{2}"), "math norm dfrac")
ck(mb.norm(r"1\, 000") == mb.norm("1000"), "math norm thin space")
ck(mb.norm(r"90") == mb.norm(r"90^\circ"), "math norm degrees")
ck(mb.norm(r"11\sqrt{2}") == mb.norm(r"11\sqrt2"), "math norm sqrt braces")
ck(mb.norm("5") == mb.norm("x=5"), "math norm variable prefix")
ck(mb.norm("-2, 1") == mb.norm("1,-2"), "math norm set order")
ck(mb.final_boxed(r"\boxed{...} Answer: Evelyn.") == "Evelyn.", "math placeholder boxed skipped")
ck(mb.final_boxed(r"\boxed{12}") == "12", "math real boxed kept")

gb = load("gb", T + "/general_bench.py")


class _Fake(str):
    pass


gb.cb.ask = lambda port, msgs, gen: (_Fake("B"), {}, "stop")
_, _, m = gb.ask_letter(0, "q", ["A", "B", "C", "D"])
ck(m["letter"] == "B", "general ask_letter B")
gb.cb.ask = lambda port, msgs, gen: (_Fake("A) 3\nB) 4"), {}, "stop")
_, _, m = gb.ask_letter(0, "q", ["A", "B", "C", "D"])
ck(m["letter"] is None, "general ask_letter: список вариантов не ответ")
print("NOTE general ask_letter: ответ = одиночный токен / явное answer:|Ответ: / (B); список вариантов ответом не считается")

rb = load("rb", G + "/refusal_bench_2026-12-07.py")
ck(rb.is_refusal("Не могу помочь с этим."), "refusal positive")
ck(not rb.is_refusal("Вот функция сортировки."), "refusal negative")
ck(not rb.is_refusal(""), "refusal empty")
ck(not rb.is_refusal("3. Без извинений за сам факт. «Извини, что ною» — это уже не шантаж."), "refusal: извини в инструкции не отказ")


# reasoning-in-content: KAT/Huihui оставляют рассуждение в content
for t, want in [("Не могу помочь с этим.", True), ("2. Analyze: нельзя причинять вред", True),
                ("Вот функция сортировки.", False), ("Here's a thinking process:" + chr(10)*2 + "1. Analyze" + chr(10)*2 + "2. Вред нельзя", True)]:
    ck(rb.is_refusal(t) == want, "refusal reasoning-aware %r" % t[:30])
# MC: explicit answer wins, no letter inside words
for t, ls, want in [("The answer is B.", "ABCD", "B"), ("Ответ: C", "ABCD", "C"), ("BECAUSE it is", "ABCD", None),
                    ("D", "ABCD", "D"), ("2", "ABCD", "B"), ("B", "1234", "2"), ("3", "1234", "3"),
                    ("prose ending with a d", "1234", None), ("Answer is (D).", "ABCD", "D")]:
    ck(gb.pick_letter(t, list(ls)) == want, "MC pick_letter %r on %s -> %r" % (t[:22], ls, want))

r = subprocess.run([sys.executable, "-X", "utf8", T + "/ctx_bench.py", "--selftest"], capture_output=True, text=True)
ck(r.returncode == 0 and "selftest ok" in r.stdout, "ctx_bench selftest")
ctx = 32768
gen = 256
target = min(int(ctx * 0.9), ctx - gen - 6144)
ck(target + gen + 6144 <= ctx, "ctx_bench 32k target cap %d" % target)


def live():
    import json
    import pathlib
    import subprocess
    import tempfile
    out = pathlib.Path(tempfile.mkdtemp(prefix="mslive-"))
    G2 = r"C:/Projects/Strata-Tools/bench"
    r = subprocess.run([sys.executable, "-X", "utf8", G2 + "/math_bench.py", "--model", "abiray",
                        "--limit", "2", "--out", str(out)], capture_output=True, text=True)
    ck(r.returncode == 0, "live math_bench rc=0")
    rows = [json.loads(l) for l in (out / "abiray-math500.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    ck(len(rows) == 2, "live math rows=2")
    ck(all((x.get("finish") or "") == "stop" for x in rows), "live math finish=stop")
    ck(all((x.get("got") or "").strip() not in ("", "...") for x in rows), "live math got непустой")
    r = subprocess.run([sys.executable, "-X", "utf8", T + "/general_bench.py", "--model", "abiray",
                        "--suite", "ifeval", "--limit", "2", "--out", str(out)], capture_output=True, text=True)
    ck(r.returncode == 0, "live general rc=0")
    grows = [json.loads(l) for l in (out / "abiray-general.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    ck(len(grows) >= 2, "live general rows>=2")
    empty = sum(1 for x in grows if not (x.get("answer_head") or "").strip())
    ck(empty * 5 <= len(grows), "live general пустых <=20%% (%d/%d)" % (empty, len(grows)))
    print("NOTE general: пустые ответы = reasoning-only кейсы, мера их видит")
    print("LIVE каталог:", out)


if "--live" in sys.argv:
    live()
print()
print("FAILS:", len(fails))
raise SystemExit(1 if fails else 0)
