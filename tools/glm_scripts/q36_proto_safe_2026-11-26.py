from pathlib import Path
import argparse
import shlex
import sys
import time

HARNESS_DIR = Path(r"E:/tmp/workflow-q35-route-selector-candidate/terminal/tools/qwen35")
sys.path.insert(0, str(HARNESS_DIR))
from q36_harness import Eng, load_prompts


def windows_argv(text):
    tokens = shlex.split(text, posix=False)
    return [token[1:-1] if len(token) >= 2 and token[0] == token[-1] and token[0] in ("\"", "'") else token
            for token in tokens]


def lines_until(eng, pred, timeout=120):
    out = []
    deadline = time.time() + timeout
    while time.time() < deadline:
        line = eng.line(max(0.1, deadline - time.time()))
        if line is None:
            break
        out.append(line)
        if line.startswith("ERR") or pred(line):
            break
    return out


def parse_pp(line):
    if not line.startswith("PP "):
        return None
    fields = line.split()
    if len(fields) < 3:
        return None
    try:
        return {"done": int(fields[1]), "fresh": int(fields[2])}
    except ValueError:
        return None


def parse_done(line):
    if not line.startswith("DONE "):
        return None
    fields = line.split()
    if len(fields) != 16:
        return None
    try:
        return {
            "produced": int(fields[1]),
            "promptTokens": int(fields[2]),
            "finish": fields[5],
            "reuse": int(fields[8]),
            "processed": int(fields[14]),
        }
    except ValueError:
        return None


def parse_badm(line):
    if not line.startswith("BADM "):
        return None
    fields = line.split()
    if len(fields) != 3:
        return None
    try:
        return {"slot": int(fields[1]), "cont": int(fields[2])}
    except ValueError:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--args", default="")
    ap.add_argument("--log", default=None)
    ap.add_argument("--context-end", action="store_true")
    a = ap.parse_args()
    args = windows_argv(a.args)
    prompts = load_prompts(str(HARNESS_DIR / "parity_prompts.ids"))
    ok = True

    def check(name, cond, extra=""):
        nonlocal ok
        ok &= bool(cond)
        print(("PASS " if cond else "FAIL ") + name + (" - " + extra if extra else ""), flush=True)

    def no_err(name, rows):
        check(name + ": no ERR", not any(line.startswith("ERR") for line in rows), str(rows[-3:]))

    def filler_for(ctx):
        filler = []
        while len(filler) < ctx + 1:
            for prompt in prompts:
                filler.extend(prompt[3:-8] or prompt)
        return filler[:ctx + 1]

    stop_log = a.log + ".stop" if a.log else None
    stop_eng = Eng(a.exe, args + ["--prefill", "256", "--super-chunk", "1"], log=stop_log)
    try:
        stop_ctx = int(stop_eng.ready.split()[1])
        filler = filler_for(stop_ctx)
        stop_tokens = min(4096, stop_ctx - 1)
        stop_eng.send("BGEN 1 1 " + ",".join(map(str, filler[:stop_tokens])))
        first = lines_until(stop_eng, lambda line: line.startswith("PP "))
        first_pp = next((parse_pp(line) for line in first if parse_pp(line)), None)
        if first_pp is not None:
            if first_pp["done"] < first_pp["fresh"]:
                stop_eng.send("STOP")
            rows = first + lines_until(stop_eng, lambda line: line.startswith("BADM"))
        else:
            rows = first
        done = next((parse_done(line) for line in rows if parse_done(line)), None)
        badm = next((parse_badm(line) for line in rows if parse_badm(line)), None)
        pp_rows = [parse_pp(line) for line in rows if parse_pp(line)]
        last_pp = pp_rows[-1] if pp_rows else None
        check("STOP during prompt exact protocol",
              first_pp is not None and
              first_pp["fresh"] == stop_tokens and
              first_pp["done"] < stop_tokens and
              done == {"produced": 0, "promptTokens": stop_tokens, "finish": "cancel", "reuse": 0,
                       "processed": last_pp["done"] if last_pp else -1} and
              0 < done["processed"] < stop_tokens and
              badm == {"slot": 1, "cont": 0} and
              sum(line.startswith("T ") for line in rows) == 0 and
              all(pp["fresh"] == stop_tokens for pp in pp_rows), str(rows[-3:]))
        no_err("STOP during prompt", rows)
    finally:
        stop_eng.close()

    eng = Eng(a.exe, args, log=a.log)
    try:
        ctx = int(eng.ready.split()[1])
        filler = filler_for(ctx)
        base = filler[:1024]
        extra = filler[1024:1280]

        eng.send("BGEN 0 1 " + ",".join(map(str, base)))
        rows = lines_until(eng, lambda line: line.startswith("BADM"))
        done = next((parse_done(line) for line in rows if parse_done(line)), None)
        badm = next((parse_badm(line) for line in rows if parse_badm(line)), None)
        check("long prompt max_new 1 exact protocol",
              done == {"produced": 1, "promptTokens": 1024, "finish": "length", "reuse": 0, "processed": 1024} and
              badm == {"slot": 0, "cont": 0} and
              sum(line.startswith("T ") for line in rows) == 1 and
              any(parse_pp(line) for line in rows), str(rows[-3:]))
        no_err("long prompt max_new 1", rows)

        eng.send("BGEN 0 1 " + ",".join(map(str, base + extra)))
        rows = lines_until(eng, lambda line: line.startswith("BADM"))
        done = next((parse_done(line) for line in rows if parse_done(line)), None)
        badm = next((parse_badm(line) for line in rows if parse_badm(line)), None)
        check("held prompt prefix exact protocol",
              done == {"produced": 1, "promptTokens": 1280, "finish": "length", "reuse": 1024, "processed": 256} and
              badm == {"slot": 0, "cont": 0} and
              sum(line.startswith("T ") for line in rows) == 1 and
              any(parse_pp(line) for line in rows), str(rows[-3:]))
        no_err("held prompt prefix", rows)

        eng.send("BGEN 3 1 " + ",".join(map(str, filler[:ctx + 1])))
        rows = lines_until(eng, lambda line: line.startswith("BADM"))
        expected_err = "ERR prompt (%d tokens) + max_new (1) exceeds the context (%d)" % (ctx + 1, ctx)
        check("context overflow exact ERR",
              rows == [expected_err] and not any(line.startswith(("PP ", "T ", "DONE ", "BADM ")) for line in rows),
              str(rows))

        if a.context_end:
            context_ids = [next(t for t in filler if t != filler[0])] + filler[:ctx - 2]
            eng.send("BGEN 3 1 " + ",".join(map(str, context_ids)))
            rows = lines_until(eng, lambda line: line.startswith("BADM"), timeout=600)
            done = next((parse_done(line) for line in rows if parse_done(line)), None)
            badm = next((parse_badm(line) for line in rows if parse_badm(line)), None)
            check("context-end exact protocol",
                  done == {"produced": 1, "promptTokens": ctx - 1, "finish": "length", "reuse": 0,
                           "processed": ctx - 1} and
                  badm == {"slot": 3, "cont": 0} and
                  sum(line.startswith("T ") for line in rows) == 1 and
                  any(parse_pp(line) for line in rows), str(rows[-3:]))
            no_err("context-end", rows)
    finally:
        eng.close()

    print("GATE", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
