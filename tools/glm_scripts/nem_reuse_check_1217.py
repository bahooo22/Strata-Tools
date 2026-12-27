"""Проверка reuse префикса (build163): 2-ходовой чат — 2-й запрос с reuse (default) vs STRATA_NEMOTRON_NO_REUSE=1.

Сравнивает ответы 2-го хода и строки «prompt N tokens = X reused + Y read ...» из лога сервера.
"""
import os, pathlib, sys, time

SCRIPTS = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
sys.path.insert(0, SCRIPTS)
import nemotron_cb as ncb

O = pathlib.Path(r"F:/tmp/nem_dec/reuse")
O.mkdir(parents=True, exist_ok=True)


class A:
    pass


def run(no_reuse, tag, port):
    if no_reuse:
        os.environ["STRATA_NEMOTRON_NO_REUSE"] = "1"
    else:
        os.environ.pop("STRATA_NEMOTRON_NO_REUSE", None)
    a = A()
    a.port = port
    a.window = "32k"
    proc = ncb.start_server(a, tag, O)
    try:
        assert ncb.wait_health(port, 900), "no health"
        m1 = [{"role": "user", "content": "Сколько будет 2+2? Ответь одной цифрой."}]
        t1 = ncb.ask(port, m1, 24)
        m2 = [{"role": "user", "content": "Сколько будет 2+2? Ответь одной цифрой."},
              {"role": "assistant", "content": "4"},
              {"role": "user", "content": "А сколько будет 3+3? Ответь одной цифрой."}]
        t2 = ncb.ask(port, m2, 24)
        return t1, t2
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()


r1 = run(False, "reuse_on", 8310)
print("REUSE ON : t1=%r f1=%s" % (r1[0][0], r1[0][2]), flush=True)
print("REUSE ON : t2=%r f2=%s" % (r1[1][0], r1[1][2]), flush=True)
r0 = run(True, "reuse_off", 8311)
print("REUSE OFF: t1=%r f1=%s" % (r0[0][0], r0[0][2]), flush=True)
print("REUSE OFF: t2=%r f2=%s" % (r0[1][0], r0[1][2]), flush=True)
print("SAME t1:", r1[0][0] == r0[0][0], "SAME t2:", r1[1][0] == r0[1][0], flush=True)
for tag in ("reuse_on", "reuse_off"):
    log = (O / (tag + "-engine.log")).read_text(errors="replace")
    for l in log.splitlines():
        if "reused" in l:
            print(tag, "|", l[:170], flush=True)
print("ALLDONE", flush=True)
