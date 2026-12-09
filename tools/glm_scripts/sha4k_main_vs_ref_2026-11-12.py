#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SHA-гейт 4k после апстрим-синка: ответ собранного main против записанного эталона.

Прежний гейт мерил пару (упакованный kit-all) vs (main) и на 11.11 дал побайтовое совпадение
с sha256 e3948d639675…, finish=length, usage 41/48. После синка main на 8 коммитов апстрима
второй бинарник той пары не пересобран, поэтому сравниваем новый main с самим эталоном:
совпало — синк не тронул генерацию при temp=0.

Промпт, окно 4096, prefill 512, port 8099 и способ запроса — из прежнего гейта (импортируем
его profile/ask, чтобы не переписывать параметры и не разъехаться с эталоном).

Запуск: python -X utf8 sha4k_main_vs_ref_2026-11-12.py [exe]
Коды: 0 sha == эталон, 1 разошлись, 2 сервер не ответил или нет бинарника (проверка не состоялась).
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import sys

GATE = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/"
                    "sha4k_kitall_vs_main_2026-11-11.py")
REF_SHA12 = "e3948d639675"
REF_USAGE = {"prompt_tokens": 41, "completion_tokens": 48}
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-12_session/sha4k-sync1211")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    spec = importlib.util.spec_from_file_location("sha4k_gate", GATE)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.GLM = OUT
    exe = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else m.ROOT / "engine" / "build" / "strata-q36.exe"
    if not exe.is_file():
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет бинарника %s" % exe)
        return 2
    print("exe: %s" % exe, flush=True)
    prof = m.profile("strata-sha4k-main-sync1211", exe, 8099)
    r = m.ask(prof, "strata-sha4k-main-sync1211")
    print(json.dumps(r, ensure_ascii=False, indent=1), flush=True)
    if not r.get("text"):
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: пустой ответ (finish=%s)" % r.get("finish"))
        return 2
    ok = r["sha256"].startswith(REF_SHA12)
    same_usage = (r.get("usage") or {}).get("prompt_tokens") == REF_USAGE["prompt_tokens"] and \
                 (r.get("usage") or {}).get("completion_tokens") == REF_USAGE["completion_tokens"]
    print("%s sha256=%s (эталон %s…), finish=%s, usage=%s/%s, профиль=%s"
          % ("PASS" if ok else "FAIL", r["sha256"], REF_SHA12, r["finish"],
             (r.get("usage") or {}).get("prompt_tokens"), (r.get("usage") or {}).get("completion_tokens"),
             prof["model_name"]))
    if not same_usage:
        print("ПРИМЕЧАНИЕ: usage разошёлся с эталонным 41/48 — сверить промпт и чанкер")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
