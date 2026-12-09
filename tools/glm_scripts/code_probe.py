"""Проверка понимания кода при разных KV-квантах Страты: один и тот же фрагмент и вопрос.

    python code_probe.py --ctx 16384 --kv-types fp32,q8_0,q5_1,q5_0,q4_0

Модель получает готовый фрагмент и объясняет его; мы сравниваем ответы дословно между KV-типами.
Модель не просят писать или дорабатывать код — только объяснить, что он делает.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import bench_strata_window as bsw  # noqa: E402

SNIPPET = r'''
private static void Patch(string user, string key)
{
    PrintColor("---- Please Wait -----", ConsoleColor.Cyan);
    PrintColor("[Customer Key]: " + key, ConsoleColor.DarkCyan);
    PrintColor("[Customer ID]: " + user, ConsoleColor.DarkCyan);
    PrintColor("---- Please Wait -----", ConsoleColor.Cyan);
    TypeDef type = GetType(_main, "Test.Application.Licensing.OldFormat.MethodChecker");
    TypeDef type2 = GetType(_main, "Application.Licensing.OldFormat.MethodData");
    TypeDef type3 = GetType(_main, "Test.Application.Method2.ResultEx");
    TypeDef type4 = GetType(_main, "Test.Application.Method2.UserMethods.UserMethodViewSubmodel");
    TypeDef type5 = GetType(_main, "Test.Application.Method2.UserMethods.UserMethodStatus");
    TypeDef type6 = GetType(_main, "Test.Application.Method2.ResultWithDescription");
    TypeDef type7 = GetType(_main, "Test.Application.Method2.MethoddEntityEx");
    type.FindMethod("get_IsChecksumOK").Body = return_bool(status: true);
    type.FindMethod("get_HasMethod").Body = return_bool(status: true);
    type.FindMethod("get_Type").Body = return_digit(0);
    type.FindMethod("get_CustomerId").Body = return_id(key);
    type2.FindMethod("get_ExpirationDate").Body = return_date(2030, 5, 5);
    type2.FindMethod("get_SubscriptionEndDate").Body = return_date(2030, 5, 5);
    type2.FindMethod("get_GenerationDate").Body = return_date(2020, 5, 5);
    type2.FindMethod("get_IsEndless").Body = return_bool(status: true);
    type2.FindMethod("get_ContainsSubscription").Body = return_bool(status: true);
    type2.FindMethod("get_MethodKey").Body = return_string(key);
    type2.FindMethod("get_UserName").Body = return_string(user);
    type2.FindMethod("get_CustomerId").Body = return_id(key);
    type2.FindMethod("get_MethodType").Body = return_digit(0);
    type6.FindMethod("get_Result").Body = return_digit(0);
    type7.FindMethod("RequiresMethod").Body = return_bool(status: false);
    type4.FindMethod("TryCreateInfoForOldMethodData").Body = return_null();
    type4.FindMethod("CheckMethod").Body = return_empty();
    type3.FindMethod("IsSuccessful").Body = return_bool(status: true);
    type3.FindMethod("ContainsWarnings").Body = return_bool(status: false);
    type3.FindMethod("Is30MinToShutdown").Body = return_bool(status: false);
    type3.FindMethod("IsFailed").Body = return_bool(status: false);
    type5.FindMethod("get_Severity").Body = return_digit(0);
}
'''

PROMPT = ("Прочитай фрагмент кода C# (dnlib, подмена тел методов) и объясни, что он делает и какие "
          "у этого последствия. Ответь 3-4 предложениями, код не пиши.\n\n" + SNIPPET)


def post(port: int, prompt: str, max_tokens: int = 400) -> dict:
    body = json.dumps({"messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens,
                       "temperature": 0, "chat_template_kwargs": {"enable_thinking": False}}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=1800) as r:
        return json.loads(r.read())


def run_type(kv: str, ctx: int, port: int, model: str, pack: str) -> dict:
    cfg = json.loads(bsw.BASE_CFG.read_text(encoding="utf-8"))
    args = list(cfg["args"])
    if model:
        for i, a in enumerate(args):
            if a == "--native":
                args[i + 1] = model
        cfg["model_name"] = pathlib.Path(model).stem.lower()[:40]
    if pack:
        cfg["tokenizer"] = pack
    for i, a in enumerate(args):
        if a == "--max-context":
            args[i + 1] = str(ctx)
    args += ["--vram-reserve-mib", "768"]
    if "--kv-type" in args:
        args[args.index("--kv-type") + 1] = kv
    else:
        args += ["--kv-type", kv]
    if "--mtp" in args:
        args[args.index("--mtp") + 1] = "0"
    else:
        args += ["--mtp", "0"]
    cfg["args"] = args
    cfg["port"] = port
    tmp = bsw.ROOT / "config" / f"_code-{kv}.json"
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    log = pathlib.Path(r"E:\tmp") / f"strata-code-{kv}.log"
    env = dict(**__import__("os").environ)
    env["PATH"] = r"F:\CUDA\cuda-13.3\bin;" + env.get("PATH", "")
    proc = subprocess.Popen([str(bsw.PY), str(bsw.STRATA / "serve" / "server.py"), "--engine", "strata",
                             "--config", str(tmp), "--port", str(port)],
                            stdout=open(log, "w", encoding="utf-8", errors="replace"), stderr=subprocess.STDOUT,
                            env=env)
    try:
        t0 = time.time()
        while time.time() - t0 < 420:
            if proc.poll() is not None:
                break
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2)
                break
            except Exception:
                time.sleep(2)
        post(port, "Say hi.", 8)
        r = post(port, PROMPT)
        answer = (r["choices"][0]["message"].get("content") or "").strip()
        return {"kv": kv, "answer": answer}
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
        subprocess.run(["taskkill", "/F", "/IM", "strata-q36.exe"], capture_output=True, text=True)
        try:
            tmp.unlink()
        except OSError:
            pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ctx", type=int, default=16384)
    ap.add_argument("--port", type=int, default=8085)
    ap.add_argument("--kv-types", default="fp32,q8_0,q5_1,q5_0,q4_0")
    ap.add_argument("--model", default=r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf")
    ap.add_argument("--pack", default=r"D:\Strata\packs\qwen36-iq4xs\tokenizer")
    a = ap.parse_args()
    out = pathlib.Path(r"E:\tmp") / f"code-probe-{a.ctx}.jsonl"
    res = []
    with out.open("w", encoding="utf-8") as fh:
        for kv in [x.strip() for x in a.kv_types.split(",") if x.strip()]:
            r = run_type(kv, a.ctx, a.port, a.model, a.pack)
            res.append(r)
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            fh.flush()
            print(f"{kv}: {r['answer'][:200].replace(chr(10), ' ')}")
    print("журнал:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
