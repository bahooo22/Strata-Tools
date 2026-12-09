#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SHA-гейт 4k: ответ kit-all против ответа main на одном промпте при temp=0.

Поднимает serve.server по очереди с профилями, у которых один и тот же промпт и параметры,
и сравнивает текст ответа побайтово (sha256) и usage. Различие — провал: улучшения движка не
должны менять генерацию на фиксированном seed.
Профили строятся из harness/config/strata-kat-iq4xs-96k-super.json заменой exe/окна/портов.

Запуск: python -X utf8 sha4k_kitall_vs_main_2026-11-11.py [--kit-exe PATH]
Коды: 0 ответы совпали, 1 разошлись, 2 сервер не поднялся или нет бинарника этой ветки.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti")
SESS = ROOT / "glm" / "2026-11-11_session"
GLM = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/kitall-smoke")
PY = ROOT / "engine" / ".venv" / "Scripts" / "python.exe"
BASE = ROOT / "harness" / "config" / "strata-kat-iq4xs-96k-super.json"
PROMPT = ("Напиши ровно шестнадцать слов о том, почему детерминизм важен для замеров. "
          "Без списков и без вступлений.")


def profile(name: str, exe: pathlib.Path, port: int) -> dict:
    d = json.loads(BASE.read_text(encoding="utf-8"))
    args = d["args"]
    args[args.index("--max-context") + 1] = "4096"
    args[args.index("--prefill") + 1] = "512"
    # Бинарник из упакованного дерева обязан опираться только на свои dll: если комплект не несёт
    # CUDA-рантайм, гейт краснеет, а не подменяется путь стенда.
    libs = [str(exe.parent)] if "gpu-infer-kit" in str(exe) else [str(exe.parent), r"F:\CUDA\cuda-13.3\bin"]
    d.update(exe=str(exe), cwd=str(exe.parent.parent if "kitall" in str(exe) or "gpu-infer-kit" in str(exe)
                                else ROOT / "engine"),
             lib_dirs=libs,
             log=str(GLM / (name + ".log")), model_name=name, port=port)
    d.pop("before_load", None)
    d.pop("before_load_strict", None)
    d.pop("before_load_timeout_s", None)
    path = GLM / (name + ".json")
    path.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return d


def ask(cfg: dict, tag: str) -> dict:
    port = cfg["port"]
    log = GLM / (tag + "_server.log")
    with log.open("w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen([str(PY), "-m", "serve.server", "--engine", "strata",
                                 "--config", str(GLM / (tag + ".json")), "--port", str(port)],
                                cwd=str(ROOT / "engine"), stdout=fh, stderr=subprocess.STDOUT)
    try:
        for _ in range(150):
            try:
                with urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=2) as r:
                    if r.status == 200:
                        break
            except Exception:                     # noqa: BLE001
                pass
            time.sleep(2)
        body = json.dumps({"model": tag, "messages": [{"role": "user", "content": PROMPT}],
                           "max_tokens": 48, "temperature": 0,
                           "reasoning_budget_tokens": 8}).encode()
        req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port, data=body,
                                     headers={"Content-Type": "application/json"})
        resp = None
        for _ in range(120):
            try:
                with urllib.request.urlopen(req, timeout=600) as r:
                    resp = json.load(r)
                break
            except urllib.error.HTTPError as exc:
                if exc.code != 503:
                    raise
                time.sleep(3)
        choice = (resp or {}).get("choices", [{}])[0]
        text = (choice.get("message") or {}).get("content") or choice.get("text") or ""
        return {"tag": tag, "text": text, "finish": choice.get("finish_reason"),
                "usage": (resp or {}).get("usage"), "sha256": hashlib.sha256(text.encode()).hexdigest()}
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()


def kit_exe_path(argv: list) -> pathlib.Path:
    """Бинарник для левой ветки гейта.

    По умолчанию - упакованное дерево, то есть ровно тот exe, который уезжает пользователю.
    Прежний прогон мерил `engine-kit-kitall/build-kit` - дерево стенда, и зелёный результат ничего
    не говорил о комплекте; молча откатываться на него снова нельзя, поэтому отсутствие упакованного
    exe читается как «проверка не состоялась» (rc=2), а не как повод подставить стенд.
    Каталог берётся тот, который пишет kit322_pack (dist/gpu-infer-kit): прежний
    gpu-infer-kit-kitall упаковщик больше не обновляет, и дефолт на него мерил бы байты
    прошлого прогона.
    """
    if "--kit-exe" in argv:
        return pathlib.Path(argv[argv.index("--kit-exe") + 1])
    return ROOT / "dist" / "gpu-infer-kit" / "bin" / "strata-q36.exe"


def main() -> int:
    GLM.mkdir(parents=True, exist_ok=True)
    kit_exe = kit_exe_path(sys.argv[1:])
    main_exe = ROOT / "engine" / "build" / "strata-q36.exe"
    for p in (kit_exe, main_exe):
        if not p.is_file():
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет бинарника %s" % p)
            return 2
    print("левая ветка гейта: %s" % kit_exe, flush=True)
    a = profile("strata-sha4k-kitall", kit_exe, 8098)
    b = profile("strata-sha4k-main", main_exe, 8099)
    print("профили записаны", flush=True)
    ra = ask(a, "strata-sha4k-kitall")
    print("kitall ответил: %r" % (ra.get("text") or "")[:80], flush=True)
    rb = ask(b, "strata-sha4k-main")
    print("main ответил: %r" % (rb.get("text") or "")[:80], flush=True)
    print(json.dumps({"kitall": ra, "main": rb}, ensure_ascii=False, indent=1))
    ok = ra["sha256"] == rb["sha256"] and ra["text"] != ""
    print("%s sha256 %s / %s; finish %s/%s" % ("PASS" if ok else "FAIL",
                                               ra["sha256"][:12], rb["sha256"][:12],
                                               ra["finish"], rb["finish"]))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
