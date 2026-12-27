#!/usr/bin/env python
"""qwen4_final_pack.py - rest of the azure-harbor-drake plan in one run.

Phases:
  smoke   - q4lite cand (merged build) vs base (build-q4lite-merge028): 3 prompts, equal, pp/tg from engine logs;
            q36 smoke is skipped unless any qwen35moe gguf exists (KAT/Huihui are gone from D:/G:).
  series  - ctx_bench full 32k/160k/200k, one server per window, 3 repeats of the same request.
  start   - START-HERE: fork_setup.py --model abiray (port 8080), health, /v1/models, one chat, /v1/status.
  tests   - finish the 4 parity targets in G:/tmp/build-qwen4-reconcile-tests and run ctest.
  report  - REPORT.md + pack-final.json.

Run: python -X utf8 qwen4_final_pack.py [--phases smoke,series,start,tests,report]
"""
import json
import os
import pathlib
import random
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

MAIN = pathlib.Path(r"C:/Projects/Strata-3060Ti")
WT = MAIN / "tmp" / "wt-qwen4-reconcile"
TERMINAL = MAIN / "engine" / "terminal"          # serve.server the fork actually runs
CAND = pathlib.Path(r"G:/tmp/build-qwen4-reconcile")
BASE_Q4 = pathlib.Path(r"G:/tmp/build-q4lite-merge028/strata.exe")
BUILD_TESTS = pathlib.Path(r"G:/tmp/build-qwen4-reconcile-tests")
CUDA = pathlib.Path(r"F:/CUDA/cuda-13.3/bin")
WORK = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-13_session/qwen4")
LOGS = WORK / "logs"

Q4 = {
    "pack": r"D:/Strata/packs/qwen4-abiray-iq4",
    "trunk": r"D:/Strata/qwen4/trunk-abiray-iq4.gguf",
    "ple": r"D:/Strata/models/Abiray/Qwen4-35B-A3B-Uncensored-i1-IQ4_XS.gguf",
    "profile": r"C:/Projects/Strata-3060Ti/tmp/qwen4-profile.bin",
    "tokenizer": r"C:/Projects/Strata-3060Ti/tmp/qt4-tokenizer",
    "arch": "qwen4exp_q4_lite",
}
Q36_MODEL_DIRS = [r"D:/Strata/models/katcoder", r"D:/Strata/models/Huihui", r"G:/Strata/models/katcoder"]
PROMPTS = [
    {"messages": [{"role": "user", "content": "Напиши функцию Python: сумма чисел Фибоначчи до n."}],
     "max_tokens": 256, "temperature": 0, "thinking": False},
    {"messages": [{"role": "user", "content": "Сколько будет 17*23? Ответь числом."}],
     "max_tokens": 64, "temperature": 0, "thinking": False},
    {"messages": [{"role": "user", "content": "Объясни одним предложением, что такое KV-кэш."}],
     "max_tokens": 128, "temperature": 0, "thinking": False},
]
LINE = re.compile(r"prompt\s+(\d+)\s+tokens.*?read in\s+\d+\s*ms\s*\(([\d.]+)\s*tok/s\).*?"
                  r"(\d+)\s+generated in\s+\d+\s*ms\s*\(([\d.]+)\s*tok/s\)")
REF = {"32k": (1276, 33.5), "160k": (1241, 47.9), "200k": (1138, 48.9)}


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def log(msg):
    print("[%s] %s" % (now(), msg), flush=True)


def free_port(start):
    for port in range(start, start + 40):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError("no free port from %d" % start)


def env_cuda():
    return {**os.environ, "PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", ""),
            "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}


def http_json(port, path, body=None, timeout=1800):
    url = "http://127.0.0.1:%d%s" % (port, path)
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, json.load(r)


def wait_health(port, proc=None, secs=1800):
    t0 = time.time()
    while time.time() - t0 < secs:
        if proc is not None and proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=3) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(5)
    return False


def stop(proc):
    if proc is None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=90)
    except Exception:
        proc.kill()


def engine_rows(log_path):
    p = pathlib.Path(log_path)
    if not p.is_file():
        return []
    rows = []
    for m in LINE.finditer(p.read_text(encoding="utf-8", errors="replace")):
        rows.append((float(m.group(2)), float(m.group(4)), int(m.group(1)), int(m.group(3))))
    return rows


def serve_start(exe, args, tokenizer, arch, port, log_path, extra_env=None):
    cfg = {"exe": str(exe), "cwd": str(pathlib.Path(exe).parent), "args": args, "tokenizer": tokenizer,
           "model_name": pathlib.Path(exe).stem, "arch": arch, "lib_dirs": [str(pathlib.Path(exe).parent), str(CUDA)],
           "log": str(pathlib.Path(log_path).resolve()), "port": port, "lazy_load": False,
           "min_free_vram_mib": 0, "env": {"PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", "")}}
    cfgp = LOGS / ("cfg-%s-%d.json" % (pathlib.Path(exe).stem, port))
    cfgp.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    env = env_cuda()
    if extra_env:
        env.update(extra_env)
    f = open(LOGS / ("serve-%d.log" % port), "wb")
    p = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "serve.server", "--engine", "strata",
                          "--config", str(cfgp), "--port", str(port)], cwd=str(TERMINAL), env=env,
                         stdout=f, stderr=subprocess.STDOUT)
    return p


def q4_args():
    return ["--pack", Q4["pack"], "--native", Q4["trunk"], "--native-dense-gguf", Q4["trunk"],
            "--ple-gguf", Q4["ple"], "--expert-profile", Q4["profile"], "--expert-cache", "auto",
            "--spec", "2", "--prefill", "4096", "--ple-io", "direct", "--max-context", "32768", "--kv", "fp16"]


# ---------------------------------------------------------------- phases
def phase_smoke(res):
    log("smoke q4: cand vs base")
    out = {"started": now(), "sides": {}}
    for tag, exe, port in (("cand", CAND / "strata.exe", 8311), ("base", BASE_Q4, 8312)):
        log_path = LOGS / ("smoke-%s-engine.log" % tag)
        if log_path.exists():
            log_path.unlink()
        proc = serve_start(exe, q4_args(), Q4["tokenizer"], Q4["arch"], port, log_path)
        rows = []
        try:
            if not wait_health(port, proc, 600):
                raise RuntimeError("serve did not start (see %s)" % log_path)
            for i, b in enumerate(PROMPTS):
                before = len(engine_rows(log_path))
                t0 = time.time()
                _, j = http_json(port, "/v1/chat/completions", b, timeout=1800)
                m = (j.get("choices") or [{}])[0].get("message", {}) or {}
                ans = (m.get("content") or m.get("reasoning_content") or "")
                er = engine_rows(log_path)
                row = {"i": i, "answer": ans, "latency_s": round(time.time() - t0, 1)}
                if len(er) > before:
                    row.update(pp_tok_s=er[-1][0], tg_tok_s=er[-1][1])
                rows.append(row)
        except Exception as e:
            rows.append({"error": str(e)[:400]})
        finally:
            stop(proc)
        out["sides"][tag] = {"exe": str(exe), "answers": rows}
        log("smoke q4 %s done: %d rows" % (tag, len(rows)))
        (WORK / "pack-smoke.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        time.sleep(5)

    ca = out["sides"].get("cand", {}).get("answers") or []
    ba = out["sides"].get("base", {}).get("answers") or []
    out["equal"] = [r.get("answer") for r in ca] == [r.get("answer") for r in ba] and len(ca) == len(ba) == 3 \
        and "error" not in ca[0] and "error" not in ba[0]
    out["both_ok"] = all("error" not in r for r in ca) and all("error" not in r for r in ba)

    kats = []
    for d in Q36_MODEL_DIRS:
        dd = pathlib.Path(d)
        if dd.is_dir():
            kats += [str(p) for p in dd.glob("*.gguf")]
    if kats:
        out["q36"] = {"skipped": "найдены qwen35moe файлы, но smoke q36 в этом прогоне не автоматизирован", "files": kats[:3]}
    else:
        out["q36"] = {"skipped": "нет ни одной qwen35moe модели (KAT/Huihui) в %s" % Q36_MODEL_DIRS}
    res["smoke"] = out
    (WORK / "pack-smoke.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def phase_series(res):
    sys.path.insert(0, str(WT / "docs" / "tools"))
    import types
    import ctx_bench as cb
    outdir = WORK / "series"
    outdir.mkdir(parents=True, exist_ok=True)
    out = {"started": now(), "windows": {}}
    for win in ("32k", "160k", "200k"):
        tag = "final-abiray-%s-full" % win
        log_path = outdir / (tag + "-engine.log")
        a = types.SimpleNamespace(model="abiray", window=win, exe=str(CAND / "strata.exe"), prefill="4096",
                                  port=cb._free_port(8330), ckpt_n=0, out=str(outdir), tag=tag)
        log("series %s: starting server on %d" % (win, a.port))
        p = cb.start_server(a, tag, outdir)
        rows = []
        try:
            if not cb.wait_health(a.port, 1800):
                raise RuntimeError("serve did not start (see %s)" % log_path)
            ctx = cb.WINDOWS[win]
            target = min(int(ctx * 0.9), ctx - 256 - 6144)
            corpus = cb.load_corpus(int(target * cb.CHARS_PER_TOKEN), seed=7)
            rnd = random.Random(7)
            n = cb.make_needle(rnd)
            q = cb.needle_question(n)
            prompt = cb.insert_at(corpus, n["text"], 0.5) + "\n\n" + q
            for rep in range(3):
                row = {"rep": rep, "needle": n["code"], "number": n["number"]}
                for attempt in range(4):
                    try:
                        before = len(cb.engine_lines(log_path))
                        t0 = time.time()
                        ans, usage = cb.ask(a.port, [{"role": "user", "content": prompt}], 256)
                        row.update(latency_s=round(time.time() - t0, 1), answer_head=ans[:120],
                                   completion_tokens=usage.get("completion_tokens"), **cb.hit(ans, n))
                        er = cb.engine_lines(log_path)
                        if len(er) > before:
                            row.update(pp_tok_s=er[-1][0], tg_tok_s=er[-1][1],
                                       engine_prompt_tokens=er[-1][2], engine_gen_tokens=er[-1][3])
                        break
                    except RuntimeError as e:
                        if "leaves no room" in str(e) and attempt < 3:
                            corpus = corpus[: int(len(corpus) * 0.85)]
                            prompt = cb.insert_at(corpus, n["text"], 0.5) + "\n\n" + q
                            continue
                        row["error"] = str(e)[:400]
                        break
                rows.append(row)
                log("series %s rep %d: pp=%s tg=%s hit=%s" % (win, rep, row.get("pp_tok_s"), row.get("tg_tok_s"),
                                                             row.get("hit_full")))
                (outdir / (tag + ".jsonl")).write_text(
                    "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
        except Exception as e:
            rows.append({"error": str(e)[:400]})
        finally:
            stop(p)
            time.sleep(10)
        pp = [r["pp_tok_s"] for r in rows if r.get("pp_tok_s")]
        tg = [r["tg_tok_s"] for r in rows if r.get("tg_tok_s")]
        med = lambda xs: round(sorted(xs)[len(xs) // 2], 1) if xs else None
        summary = {"window": win, "tag": tag, "rows": rows, "pp_median": med(pp), "tg_median": med(tg),
                   "ref_pp": REF[win][0], "ref_tg": REF[win][1],
                   "dpp_pct": round((med(pp) / REF[win][0] - 1) * 100, 1) if pp else None,
                   "dtg_pct": round((med(tg) / REF[win][1] - 1) * 100, 1) if tg else None}
        out["windows"][win] = summary
        (outdir / (tag + "-summary.json")).write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n",
                                                     encoding="utf-8")
        log("series %s done: pp=%s (%s%%) tg=%s (%s%%)" % (win, summary["pp_median"], summary["dpp_pct"],
                                                          summary["tg_median"], summary["dtg_pct"]))
    res["series"] = out
    (WORK / "pack-series.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def phase_start(res):
    log("START-HERE: fork_setup abiray")
    port = 8080
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            port = free_port(8180)
    env = env_cuda()
    env["STRATA_FORK_STRATA_EXE"] = str(CAND / "strata.exe")
    f = open(LOGS / "starthere.log", "wb")
    p = subprocess.Popen([sys.executable, "-X", "utf8", "fork_setup.py", "--model", "abiray", "--port", str(port)],
                         cwd=str(WT / "terminal"), env=env, stdout=f, stderr=subprocess.STDOUT)
    out = {"started": now(), "port": port, "exe": str(CAND / "strata.exe")}
    try:
        out["health"] = wait_health(port, p, 1800)
        if out["health"]:
            st, models = http_json(port, "/v1/models", timeout=60)
            out["models_status"] = st
            out["models"] = [m.get("id") for m in (models.get("data") or [])][:4]
            t0 = time.time()
            st, j = http_json(port, "/v1/chat/completions",
                              {"messages": [{"role": "user", "content": "Сколько будет 2+2? Ответь числом."}],
                               "max_tokens": 16, "temperature": 0}, timeout=1200)
            m = (j.get("choices") or [{}])[0].get("message", {}) or {}
            out["chat"] = {"status": st, "answer": (m.get("content") or m.get("reasoning_content") or "")[:200],
                           "latency_s": round(time.time() - t0, 1)}
            st, j = http_json(port, "/v1/status", timeout=60)
            out["status_endpoint"] = {"code": st, "keys": sorted(j)[:12]}
            try:
                st, _ = http_json(port, "/v1/settings", timeout=30)
                out["settings_endpoint"] = {"code": st}
            except urllib.error.HTTPError as e:
                out["settings_endpoint"] = {"code": e.code, "note": "эндпоинта нет; состояние снимается с /v1/status"}
    except Exception as e:
        out["error"] = str(e)[:400]
    finally:
        stop(p)
    log("START-HERE done: health=%s chat=%s" % (out.get("health"), (out.get("chat") or {}).get("answer", "")[:60]))
    res["start"] = out
    (WORK / "pack-start.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def phase_tests(res):
    log("tests: build parity targets")
    cmake = MAIN / "engine" / "terminal" / ".venv" / "Scripts" / "cmake.exe"
    if not cmake.is_file():
        cmake = pathlib.Path(shutil.which("cmake") or "cmake")
    targets = ["gemm_w16_parity", "iq_multi_parity", "native_expert_down_ref_test", "native_grouped_parity"]
    cmd = [str(cmake), "--build", str(BUILD_TESTS), "--target", *targets, "--", "-j", "6"]
    out = {"started": now(), "cmd": " ".join(cmd)}
    try:
        r = subprocess.run(cmd, cwd=str(WT), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=3000)
        out["build_rc"] = r.returncode
        out["build_tail"] = (r.stdout or "").strip().splitlines()[-5:] + (r.stderr or "").strip().splitlines()[-5:]
        (LOGS / "tests-build.log").write_text((r.stdout or "") + "\n" + (r.stderr or ""), encoding="utf-8")
        ctest = MAIN / "engine" / "terminal" / ".venv" / "Scripts" / "ctest.exe"
        if not ctest.is_file():
            ctest = pathlib.Path(shutil.which("ctest") or "ctest")
        r2 = subprocess.run([str(ctest), "-R", "native_grouped_parity|iq_multi_parity|native_expert_down_ref|gemm_w16",
                             "--output-on-failure"], cwd=str(BUILD_TESTS), capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=900)
        out["ctest_rc"] = r2.returncode
        out["ctest_tail"] = (r2.stdout or "").strip().splitlines()[-12:]
        (LOGS / "tests-ctest.log").write_text((r2.stdout or "") + "\n" + (r2.stderr or ""), encoding="utf-8")
    except subprocess.TimeoutExpired as e:
        out["error"] = "timeout: %s" % e
    except Exception as e:
        out["error"] = str(e)[:400]
    log("tests done: build_rc=%s ctest_rc=%s" % (out.get("build_rc"), out.get("ctest_rc")))
    res["tests"] = out
    (WORK / "pack-tests.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def phase_report(res):
    head = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    main_ref = subprocess.run(["git", "-C", str(MAIN / "engine"), "rev-parse", "main"],
                              capture_output=True, text=True).stdout.strip()
    sm = res.get("smoke") or {}
    se = res.get("series") or {}
    st = res.get("start") or {}
    te = res.get("tests") or {}
    lines = ["# qwen4: итог прогона (merged build)", "",
             "- Когда: %s" % now(),
             "- Worktree HEAD (task/QWEN4-RECONCILE): `%s`" % head,
             "- main ref: `%s` (перенос — отдельным шагом после приёмки)" % main_ref,
             "- Кандидат: `%s`" % (CAND / "strata.exe"),
             ""]
    lines += ["## Smoke q4lite (cand vs base)", ""]
    if sm.get("sides"):
        for tag in ("cand", "base"):
            side = sm["sides"][tag]
            pps = [r.get("pp_tok_s") for r in side["answers"] if r.get("pp_tok_s")]
            tgs = [r.get("tg_tok_s") for r in side["answers"] if r.get("tg_tok_s")]
            lines.append("- %s: pp=%s, tg=%s, ответов=%d" % (tag, pps, tgs, len(side["answers"])))
        lines += ["- equal: **%s**" % sm.get("equal"), "- q36: %s" % (sm.get("q36") or {}).get("skipped", "—"), ""]
    lines += ["## Серия 32k/160k/200k (ctx_bench full, 3 повтора, один сервер на окно)", "",
              "| окно | pp med | эталон | Δ | tg med | эталон | Δ | hits |", "|---|---|---|---|---|---|---|---|"]
    for win in ("32k", "160k", "200k"):
        w = (se.get("windows") or {}).get(win)
        if not w:
            lines.append("| %s | — | — | — | — | — | — | — |" % win)
            continue
        hits = sum(1 for r in w["rows"] if r.get("hit_full"))
        lines.append("| %s | %s | %s | %s%% | %s | %s | %s%% | %d/3 |" % (
            win, w.get("pp_median"), w.get("ref_pp"), w.get("dpp_pct"), w.get("tg_median"),
            w.get("ref_tg"), w.get("dtg_pct"), hits))
    lines += ["", "## START-HERE (fork_setup.py abiray, merged exe)", "",
              "- health: %s, port: %s" % (st.get("health"), st.get("port")),
              "- /v1/models: %s %s" % (st.get("models_status"), st.get("models")),
              "- chat: %s" % (st.get("chat") or {}),
              "- /v1/status: %s" % (st.get("status_endpoint") or {}),
              "- /v1/settings: %s" % (st.get("settings_endpoint") or {}), ""]
    lines += ["## Parity-тесты", "",
              "- build rc: %s" % te.get("build_rc"), "- ctest rc: %s" % te.get("ctest_rc"),
              "- ctest tail: `%s`" % " | ".join((te.get("ctest_tail") or [])[-4:]), ""]
    (WORK / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    res["report"] = str(WORK / "REPORT.md")
    log("report written: %s" % (WORK / "REPORT.md"))


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--phases", default="smoke,series,start,tests,report")
    a = ap.parse_args()
    LOGS.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    res = {}
    if (WORK / "pack-final.json").is_file():
        try:
            res = json.loads((WORK / "pack-final.json").read_text(encoding="utf-8"))
        except Exception:
            res = {}
    table = {"smoke": phase_smoke, "series": phase_series, "start": phase_start,
             "tests": phase_tests, "report": phase_report}
    for name in [p.strip() for p in a.phases.split(",") if p.strip()]:
        if name not in table:
            raise SystemExit("unknown phase: %s" % name)
        t0 = time.time()
        try:
            table[name](res)
        except Exception as e:
            res[name + "_crash"] = str(e)[:500]
            log("phase %s CRASH: %s" % (name, str(e)[:300]))
        (WORK / "pack-final.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        log("phase %s: %.1f s" % (name, time.time() - t0))
    log("ALL DONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
