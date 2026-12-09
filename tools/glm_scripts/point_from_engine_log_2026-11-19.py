"""Точка, которую носитель не записал, восстанавливается из лога движка - тем же regex, что у live_strata.

    python point_from_engine_log_2026-11-19.py [--write]

Зачем: прогон `grid16-new-mq16-1` (сборка без MMQ, клетка kat-iq4xs 160k) дочитался до финальной
строки движка, но фоновая команда инструмента была снята собственным лимитом в 1800 с, поэтому
в журнал попала только строка отказа старта, а цифра осталась в `grid16-kat-iq4xs-160k-t1-strata.log`.
Числа берутся из первичника (строка движка и tmp-конфиг точки), ни одно поле не переписывается
вручную; схема повторена по успешной записи той же серии, поэтому свод читает обе ноги одинаково.

Что различает отказы: `строка итога не найдена` (прогон не завершился) отделён от
`цифра не разобрана` (строка есть, но битая) - иначе восстановление стало бы догадкой.
Код возврата: 0 - запись снята (и, с --write, дописана); 2 - входа нет; 3 - разбор не удался.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import sys

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
SESS = GLM / "2026-11-19_session"
JOURNAL = SESS / "grid16-2026-11-19.jsonl"
MASTER = pathlib.Path(r"E:\tmp\master.txt")
TMP_CFG = pathlib.Path(r"E:\tmp\strata-8186.json")
ENGINE_LOG = SESS / "grid16-kat-iq4xs-160k-t1-strata.log"
SERVER_LOG = pathlib.Path(r"E:\tmp\strata-8186_server.log")
RE_SUMMARY = re.compile(
    r"(strata serve: session \d+: prompt (\d+) tokens = (\d+) reused \+ (\d+) read in (\d+) ms "
    r"\(([\d.]+) tok/s\), (\d+) generated in (\d+) ms \(([\d.]+) tok/s\), drafts accepted[^\n]*)")
RE_ARGS = {
    "--native": "model_path", "--max-context": "ctx", "--att-mb": "att_mb",
    "--vram-reserve-mib": "reserve_mib", "--prefill": "prefill", "--super-chunk": "super",
    "--kv-type": "kv_type", "--mtp": "mtp",
}
TAG = "grid16-new-mq16-1"
BUILD = "sync1911-build-strata"


def arg_of(args: list[str], flag: str) -> str | None:
    return args[args.index(flag) + 1] if flag in args else None


def build(log_text: str, cfg: dict, master_len: int, stamp: dt.datetime) -> tuple[dict | None, str]:
    """Из строки движка + конфига точки - запись той же схемы, что пишет серия."""
    m = None
    for m in RE_SUMMARY.finditer(log_text):
        pass                       # берём последнюю итоговую строку: до неё могли быть прогревочные
    if not m:
        return None, "строка итога не найдена"
    try:
        prompt, reused, read, prefill_ms, pp = int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5)), float(m.group(6))
        gen_n, gen_ms, tg = int(m.group(7)), int(m.group(8)), float(m.group(9))
    except (IndexError, ValueError):
        return None, "цифра не разобрана"
    if pp <= 0 or tg <= 0 or prompt <= 0:
        return None, f"цифра не разобрана (pp {pp}, tg {tg}, prompt {prompt})"
    args = cfg.get("args") or []
    env = cfg.get("env") or {}
    ctx = int(arg_of(args, "--max-context") or cfg.get("ctx") or 0) or None
    rec = {
        "leg": "strata", "family": "kat-iq4xs", "window": "160k", "ctx": ctx,
        "chars": len(MASTER.read_text(encoding="utf-8", errors="replace")[:440000]) if MASTER.is_file() else None,
        "port": cfg.get("port"), "super": env.get("STRATA_Q36_SUPER_CHUNK") or arg_of(args, "--super-chunk"),
        "att_mb": arg_of(args, "--att-mb"), "reserve_mib": arg_of(args, "--vram-reserve-mib"),
        "model_path": arg_of(args, "--native"), "engine": m.group(1).strip(), "markers": [], "knobs": {},
        "rc": 0, "seconds": None,
        "note": ["запись восстановлена из лога движка: фоновая команда носителя снята лимитом инструмента (1800 с)"],
        "point": {"cfg": str(TMP_CFG), "prefill": arg_of(args, "--prefill"), "chars": 440000,
                  "usage": {"prompt_tokens": prompt, "completion_tokens": gen_n,
                            "total_tokens": prompt + gen_n,
                            "prompt_tokens_details": {"cached_tokens": reused}},
                  "finish": "length"},
        "pp": pp, "tg": tg, "prefill_ms": prefill_ms, "gen_ms": gen_ms,
        "fill": round(prompt / ctx, 2) if ctx else None, "master_len": master_len,
        "combo": f"{arg_of(args, '--att-mb')}|{env.get('STRATA_Q36_SUPER_CHUNK') or arg_of(args, '--super-chunk')}",
        "stamp": stamp.strftime("%Y-%m-%dT%H:%M:%S"), "build": BUILD, "tag": TAG,
    }
    if SERVER_LOG.is_file():
        t = SERVER_LOG.read_text(encoding="utf-8", errors="replace")
        g = re.findall(r"done: (\d+) tokens in (\d+) s", t)
        if g:
            rec["seconds"] = float(g[-1][1])
    return rec, "ок"


def selftest(tmp: pathlib.Path) -> int:
    cfg = {"port": 8186, "env": {"STRATA_Q36_SUPER_CHUNK": "8"},
           "args": ["--native", "M.gguf", "--max-context", "163840", "--att-mb", "256",
                    "--vram-reserve-mib", "512", "--prefill", "2048"]}
    good = ("strata serve: session 0: prompt 139293 tokens = 0 reused + 139293 read in 2588018 ms "
            "(53.8 tok/s), 256 generated in 26231 ms (9.8 tok/s), drafts accepted 0 of 0 (length)\n")
    r, why = build(good, cfg, 430080, dt.datetime(2026, 11, 19, 7, 23))
    print(f"саботаж 1: {why} | pp {r and r['pp']} tg {r and r['tg']} ctx {r and r['ctx']} fill {r and r['fill']} combo {r and r['combo']}")
    if not r or r["pp"] != 53.8 or r["tg"] != 9.8 or r["ctx"] != 163840 or r["combo"] != "256|8":
        print("ПРОВАЛ: разбор эталонной строки неверен"); return 3
    r2, why2 = build("strata-q36: warmed up in 38.4 s\n", cfg, 430080, dt.datetime(2026, 11, 19, 7, 23))
    print(f"саботаж 2 (прогон не завершился): {why2} | запись {r2}")
    if r2 is not None or "не найдена" not in why2:
        print("ПРОВАЛ: незавершённый прогон выдал запись"); return 3
    bad = ("strata serve: session 0: prompt 139293 tokens = 0 reused + 139293 read in 2588018 ms "
           "(0.0 tok/s), 256 generated in 26231 ms (9.8 tok/s), drafts accepted 0 of 0 (length)\n")
    r3, why3 = build(bad, cfg, 430080, dt.datetime.now())
    print(f"саботаж 3 (нулевая скорость - разбор не прошёл): {why3} | запись {r3}")
    if r3 is not None or "не разобрана" not in why3:
        print("ПРОВАЛ: нулевая цифра выдала запись"); return 3
    print("саботаж-контроль: зелёный")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--journal", default=str(JOURNAL))
    a = ap.parse_args()
    sys.stdout.reconfigure(errors="backslashreplace")
    if a.selftest:
        import tempfile
        return selftest(pathlib.Path(tempfile.mkdtemp(prefix="pft-")))
    for p in (ENGINE_LOG, TMP_CFG):
        if not p.is_file():
            print(f"ОТКАЗ: нет входа {p}")
            return 2
    rec, why = build(ENGINE_LOG.read_text(encoding="utf-8", errors="replace"),
                     json.loads(TMP_CFG.read_text(encoding="utf-8")),
                     len(MASTER.read_text(encoding="utf-8", errors="replace")[:440000]) if MASTER.is_file() else 0,
                     dt.datetime.fromtimestamp(ENGINE_LOG.stat().st_mtime))
    if not rec:
        print(f"ОТКАЗ: {why} - восстановления не будет, цифра не выдумана")
        return 3
    print(f"снята запись: pp {rec['pp']} / tg {rec['tg']} при prefill {rec['prefill_ms']:,} мс "
          f"({round(rec['prefill_ms']/1000/60,1)} мин), tg {rec['gen_ms']:,} мс, секунд {rec['seconds']}, stamp {rec['stamp']}")
    jp = pathlib.Path(a.journal)
    if a.write:
        if any(json.loads(l).get("tag") == TAG and json.loads(l).get("pp")
               for l in jp.read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()):
            print(f"ОТКАЗ: тег {TAG} уже есть в журнале с цифрой - дубль не пишем")
            return 2
        with jp.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(f"дописано в {jp}")
    else:
        print("(без --write: журнал не тронут)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
