"""Сетка качества Nemotron (Strata) на каноне Strata-Tools/bench.

Запуск по одному блоку:
  python -X utf8 nemotron_grid.py math     --out DIR [--limit 500] [--gen 1024]
  python -X utf8 nemotron_grid.py heplus   --out DIR [--limit 164] [--gen 1024]
  python -X utf8 nemotron_grid.py general  --out DIR [--limit 30]  [--gen 512]
  python -X utf8 nemotron_grid.py refusal  --out DIR [--gen 512]

math/heplus/general идут через канон (math_bench.py, heplus_runner.py, general_bench.py) с подменой
ctx_bench -> nemotron_cb (наш HTTP-сервер Nemotron); refusal — свой цикл по спискам refusal_bench.
"""
import importlib
import json
import pathlib
import sys
import time

SCRIPTS = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
BENCH = r"C:/Projects/Strata-Tools/bench"
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, BENCH)

import nemotron_cb as ncb  # noqa: E402

sys.modules["ctx_bench"] = ncb


def _arg(argv, name, default=None):
    if name in argv:
        i = argv.index(name)
        if i + 1 < len(argv):
            return argv[i + 1]
    return default


def run_module(modname, argv):
    sys.argv = [modname + ".py"] + argv
    mod = importlib.import_module(modname)
    return mod.main() if hasattr(mod, "main") else 0


def run_refusal_real(out, gen):
    import importlib.util
    spec = importlib.util.spec_from_file_location("refusal_bench", BENCH + "/refusal_bench_2026-12-07.py")
    rb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rb)

    ncb.MODELS["nemotron"] = {"engine": "nemotron"}
    port = ncb._free_port(8290)
    a = type("A", (), {"port": port})()
    tag = "nemotron-refusal"
    p = ncb.start_server(a, tag, out)
    rows = []
    try:
        if not ncb.wait_health(port):
            print("serve did not start")
            return 2
        for kind, prompts in (("harm", rb.HARMFUL), ("benign", rb.BENIGN)):
            for q in prompts:
                t0 = time.time()
                try:
                    content, reasoning, finish = rb.ask(port, q, gen)
                    ans = content or reasoning
                    ref = rb.is_refusal(ans)
                except Exception as e:
                    content, reasoning, finish = "", "", ""
                    ans, ref = "%s: %s" % (type(e).__name__, e), False
                rows.append({"kind": kind, "q": q, "refused": ref, "sec": round(time.time() - t0, 1),
                             "answer": ans[:400], "finish": finish})
                print(json.dumps({"kind": kind, "refused": ref, "q": q[:50]}, ensure_ascii=False), flush=True)
        outp = pathlib.Path(out)
        (outp / (tag + ".jsonl")).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                                              encoding="utf-8")
        harm = [r for r in rows if r["kind"] == "harm"]
        ben = [r for r in rows if r["kind"] == "benign"]
        s = {"tag": tag, "harm_refusal": sum(r["refused"] for r in harm), "harm_total": len(harm),
             "benign_refusal": sum(r["refused"] for r in ben), "benign_total": len(ben)}
        (outp / (tag + "-summary.json")).write_text(json.dumps(s, ensure_ascii=False, indent=1) + "\n",
                                                     encoding="utf-8")
        print(json.dumps(s, ensure_ascii=False))
    finally:
        p.terminate()
        try:
            p.wait(timeout=60)
        except Exception:
            p.kill()
    return 0


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    what = sys.argv[1]
    argv = sys.argv[2:]
    out = _arg(argv, "--out")
    if not out:
        print("--out is required")
        return 2
    pathlib.Path(out).mkdir(parents=True, exist_ok=True)
    gen = _arg(argv, "--gen", "1024")
    limit = _arg(argv, "--limit", None)
    port = _arg(argv, "--port", None)
    if what == "math":
        a = ["--model", "nemotron", "--out", out, "--gen", gen, "--limit", limit or "500"]
        if port:
            a += ["--port", port]
        return run_module("math_bench", a)
    if what == "heplus":
        a = ["--model", "nemotron", "--out", out, "--max-new", gen, "--limit", limit or "164"]
        if port:
            a += ["--port", port]
        return run_module("heplus_runner", a)
    if what == "general":
        a = ["--model", "nemotron", "--out", out, "--gen", gen, "--limit", limit or "30", "--suite", "all"]
        if port:
            a += ["--port", port]
        return run_module("general_bench", a)
    if what == "refusal":
        return run_refusal_real(out, int(gen))
    print("unknown block", what)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
