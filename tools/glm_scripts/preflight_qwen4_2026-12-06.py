#!/usr/bin/env python
"""preflight_qwen4_2026-12-06.py - проверка запуска ДО серии прогонов (одна точка правды).

Запускает сервер (serve.server из указанного root) с cfg, ждёт /health, затем проверяет строку
`engine started:`: нет "unknown argument", --kv ∈ {fp16,int8,fp8,q4_0,k8v4}, --draft-conf присутствует
(если DFlash2), и печатает её. rc=0 — можно гонять; rc!=0 — серию НЕ запускать.

  python preflight_qwen4_2026-12-06.py --server-root .../terminal --exe ... --pack ... --trunk ... --ple ... --tag pf
"""
import argparse, json, pathlib, re, subprocess, sys, tempfile, time, urllib.request

CUDA = pathlib.Path(r"F:/CUDA/cuda-13.3/bin")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--server-root", required=True)
    ap.add_argument("--exe", required=True)
    ap.add_argument("--pack", required=True)
    ap.add_argument("--trunk", required=True)
    ap.add_argument("--ple", required=True)
    ap.add_argument("--port", type=int, default=8195)
    ap.add_argument("--ctx", type=int, default=32768)
    ap.add_argument("--kv", default="auto")
    ap.add_argument("--drafting", default="")
    ap.add_argument("--draft-pack", default="")
    ap.add_argument("--draft-conf-auto", action="store_true")
    ap.add_argument("--spec-auto", action="store_true")
    ap.add_argument("--tag", default="preflight")
    a = ap.parse_args()
    log = pathlib.Path(r"E:/tmp") / (a.tag + "-preflight-engine.log")
    if log.is_file():
        log.unlink()
    args = ["--pack", a.pack, "--native", a.trunk, "--native-dense-gguf", a.trunk, "--ple-gguf", a.ple,
            "--expert-profile", r"C:/Projects/Strata-3060Ti/tmp/qwen4-profile.bin", "--expert-cache", "auto",
            "--spec", "6", "--prefill", "4096", "--ple-io", "direct", "--max-context", str(a.ctx), "--kv", a.kv]
    cfg = {"exe": a.exe, "cwd": str(pathlib.Path(a.exe).parent), "args": args,
           "tokenizer": r"C:/Projects/Strata-3060Ti/tmp/qt4-tokenizer", "model_name": a.tag,
           "arch": "qwen4exp_q4_lite", "lib_dirs": [str(pathlib.Path(a.exe).parent), str(CUDA)], "log": str(log),
           "port": a.port, "lazy_load": False, "min_free_vram_mib": 0, "kv": a.kv,
           "env": {"PATH": str(CUDA)}}
    if a.drafting:
        cfg["drafting"] = a.drafting
        cfg["draft_model"] = a.draft_pack
        cfg["dflash2"] = {"pack": a.draft_pack, "family": "qwen4", "tap": "block-input"}
        cfg["args"] += ["--mtp-draft-vocab", r"E:/tmp/dummy-vocab.bin"]
    if a.draft_conf_auto:
        cfg["draft_conf"] = "auto"
    if a.spec_auto:
        cfg["spec"] = "auto"
    pathlib.Path(r"E:/tmp").mkdir(exist_ok=True)
    pathlib.Path(r"E:/tmp/dummy-vocab.bin").touch()
    cfgp = pathlib.Path(tempfile.gettempdir()) / "preflight-cfg.json"
    cfgp.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    p = subprocess.Popen([sys.executable, "-m", "serve.server", "--engine", "strata", "--config", str(cfgp), "--port", str(a.port)],
                         cwd=a.server_root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         env={**__import__("os").environ, "PATH": str(CUDA) + ";" + __import__("os").environ.get("PATH", "")})
    ok = False
    try:
        t0 = time.time()
        while time.time() - t0 < 180:
            try:
                with urllib.request.urlopen("http://127.0.0.1:%d/health" % a.port, timeout=3) as r:
                    if r.status == 200:
                        ok = True
                        break
            except Exception:
                time.sleep(3)
    finally:
        p.terminate()
        try:
            out = p.communicate(timeout=30)[0] or ""
        except subprocess.TimeoutExpired:
            p.kill()
            out = ""
    text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
    m = re.findall(r"engine started: (.*)", text)
    line = m[-1] if m else ""
    kv = re.findall(r"--kv (\w+)", line)
    conf = re.findall(r"--draft-conf ([\d.]+)", line)
    problems = []
    if not ok:
        problems.append("serve не поднялся")
    if "unknown argument" in text:
        problems.append("unknown argument")
    if kv and kv[-1] not in ("fp16", "int8", "fp8", "q4_0", "k8v4"):
        problems.append("kv=" + kv[-1])
    if a.drafting and not conf:
        problems.append("нет --draft-conf при DFlash2")
    print(json.dumps({"health": ok, "kv": kv[-1] if kv else None, "draft_conf": conf[-1] if conf else None,
                      "problems": problems, "engine_line_ok": bool(line)}, ensure_ascii=False))
    for key in ("K2", "K5", "K7"):
        for ln in out.splitlines():
            if key + ":" in ln:
                print(ln.strip()[:120])
    return 0 if not problems else 3


if __name__ == "__main__":
    raise SystemExit(main())
