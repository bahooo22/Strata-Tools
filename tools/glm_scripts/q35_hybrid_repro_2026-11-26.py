from pathlib import Path
import argparse
import os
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
        print(line, flush=True)
        if line.startswith("ERR"):
            return out, True
        if pred(line):
            return out, True
    return out, False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--args", default="")
    ap.add_argument("--log", default=None)
    ap.add_argument("--blocking", action="store_true")
    a = ap.parse_args()
    env = dict(os.environ)
    env.pop("STRATA_Q36_ROUTE_SELECTOR", None)
    env["STRATA_Q36_ROUTE_TRACE"] = "0"
    if a.blocking:
        env["CUDA_LAUNCH_BLOCKING"] = "1"
    prompts = load_prompts(str(HARNESS_DIR / "parity_prompts.ids"))
    eng = Eng(a.exe, windows_argv(a.args), env=env, log=a.log)
    ok = False
    try:
        eng.send("BGEN 0 1 " + ",".join(map(str, prompts[0])))
        rows, matched = lines_until(eng, lambda line: line.startswith("BADM"))
        if not matched or rows[-1] != "BADM 0 0" or any(line.startswith("ERR") for line in rows):
            print("REPRO FAIL first admission", flush=True)
            return 1
        eng.send("BGEN 0 200 " + ",".join(map(str, prompts[1])))
        rows, matched = lines_until(eng, lambda line: line.startswith("BADM"))
        if not matched or rows[-1] != "BADM 0 1" or any(line.startswith("ERR") for line in rows):
            print("REPRO FAIL second admission", flush=True)
            return 1
        rows, matched = lines_until(eng, lambda line: line.startswith("BDONE 0"), timeout=120)
        ok = matched and not any(line.startswith("ERR") for line in rows)
        print("REPRO " + ("PASS" if ok else "FAIL"), flush=True)
        return 0 if ok else 1
    except SystemExit as exc:
        print("REPRO FAIL " + str(exc), flush=True)
        return 1
    finally:
        eng.close()


if __name__ == "__main__":
    sys.exit(main())
