"""Сверка конфигов harness окон q36 с образцом: ключи, типы, args, ожидаемые значения.

    python check_context_configs.py --base strata-kat-iq4xs-128k.json \
        strata-kat-iq4xs-160k.json strata-kat-iq4xs-256k.json
    python check_context_configs.py --selftest

Проверяет: JSON читается; набор ключей совпадает с образцом; типы значений совпадают; args — пары
«флаг значение», флаги уникальны, значения не начинаются с «--»; обязательные флаги на месте; для
известных окон (64k/80k/96k/128k/160k/256k) значения max-context/att-mb/reserve/prefill/mtp/port
совпадают с EXPECTED. rc=0 — всё сошлось, 1 — расхождения, 2 — файл не читается.
"""
import argparse
import json
import os
import sys
import tempfile

REQUIRED_ARGS = ["--native", "--max-context", "--chunk", "--batch", "--no-graph", "--prefill", "--mtp",
                 "--kv-type", "--vram-reserve-mib"]
BOOLEAN_ARGS = {"--no-graph", "--no-token-graph", "--greedy", "--serve", "--vision", "--no-warmup", "--batch-mtp"}

EXPECTED = {
    "strata-kat-iq4xs-64k.json":  {"ctx": "65536",  "att": "64",  "reserve": "512", "prefill": "2048", "mtp": "2", "port": 8082},
    "strata-kat-iq4xs-80k.json":  {"ctx": "81920",  "att": "64",  "reserve": "512", "prefill": "2048", "mtp": "2", "port": 8082},
    "strata-kat-iq4xs-96k.json":  {"ctx": "98304",  "att": "256", "reserve": "512", "prefill": "2048", "mtp": "2", "port": 8082},
    "strata-kat-iq4xs-128k.json": {"ctx": "131072", "att": None,   "reserve": "1024", "prefill": "2048", "mtp": "0", "port": 8082},
    "strata-kat-iq4xs-160k.json": {"ctx": "163840", "att": "256", "reserve": "512", "prefill": "2048", "mtp": "0", "port": 8090},
    "strata-kat-iq4xs-256k.json": {"ctx": "262144", "att": "256", "reserve": "512", "prefill": "2048", "mtp": "0", "port": 8091},
}


def load(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def arg_map(args):
    m = {}
    i = 0
    while i < len(args):
        flag = args[i]
        if not flag.startswith("--"):
            raise ValueError("значение без флага на позиции %d: %r" % (i, flag))
        if flag in m:
            raise ValueError("флаг повторён: %s" % flag)
        if flag in BOOLEAN_ARGS:
            m[flag] = ""
            i += 1
            continue
        if i + 1 >= len(args) or args[i + 1].startswith("--"):
            raise ValueError("у флага %s нет значения" % flag)
        m[flag] = args[i + 1]
        i += 2
    return m


def check(base_path, cfg_path):
    base = load(base_path)
    cfg = load(cfg_path)
    name = os.path.basename(cfg_path)
    bad = []
    if set(cfg) != set(base):
        bad.append("ключи: лишние %s, недостающие %s" % (sorted(set(cfg) - set(base)), sorted(set(base) - set(cfg))))
    for k in sorted(set(cfg) & set(base)):
        if type(cfg[k]) is not type(base[k]):
            bad.append("тип %s: %s против %s" % (k, type(cfg[k]).__name__, type(base[k]).__name__))
    try:
        am = arg_map(cfg.get("args", []))
        bm = arg_map(base.get("args", []))
    except ValueError as e:
        bad.append("args: %s" % e)
        am, bm = {}, {}
    for flag in REQUIRED_ARGS:
        if flag not in am:
            bad.append("нет обязательного флага %s" % flag)
    for flag in bm:   # всё, что было в образце, должно остаться
        if flag not in am:
            bad.append("потерян флаг образца %s" % flag)
    exp = EXPECTED.get(name)
    if exp:
        pairs = {"ctx": "--max-context", "att": "--att-mb", "reserve": "--vram-reserve-mib",
                 "prefill": "--prefill", "mtp": "--mtp"}
        for key, flag in pairs.items():
            want = exp.get(key)
            if want is None:
                continue
            got = am.get(flag)
            if got != want:
                bad.append("%s: %r, ожидалось %r" % (flag, got, want))
        if cfg.get("port") != exp["port"]:
            bad.append("port: %r, ожидалось %r" % (cfg.get("port"), exp["port"]))
        want_name = name[len("strata-"):-len(".json")]
        if cfg.get("model_name") != want_name:
            bad.append("model_name: %r, ожидалось %r" % (cfg.get("model_name"), want_name))
    return bad, am


def selftest():
    base = {"exe": "x", "cwd": "x", "args": ["--native", "m", "--max-context", "131072", "--chunk", "128",
            "--batch", "1", "--no-graph", "--prefill", "2048", "--mtp", "0", "--kv-type", "q4_0",
            "--vram-reserve-mib", "1024"], "model_name": "m", "port": 8082}
    good = dict(base)
    good["args"] = list(base["args"])
    with tempfile.TemporaryDirectory() as td:
        pb = os.path.join(td, "strata-kat-iq4xs-128k.json")
        pg = os.path.join(td, "strata-kat-iq4xs-160k.json")
        with open(pb, "w", encoding="utf-8") as f:
            json.dump(base, f)
        with open(pg, "w", encoding="utf-8") as f:
            json.dump(good, f)
        bad, _ = check(pb, pg)
        # 160k: ctx/port не совпадают с EXPECTED — это обязано быть поймано
        if not any("--max-context" in b for b in bad):
            print("ОТКАЗ: неверный max-context не пойман")
            return 1
        g2 = json.loads(json.dumps(base))
        g2["args"] = list(base["args"]) + ["--draft-vocab", "8192", "--att-mb", "256"]
        g2["port"] = 8090
        g2["args"][g2["args"].index("--max-context") + 1] = "163840"
        g2["args"][g2["args"].index("--vram-reserve-mib") + 1] = "512"
        g2["model_name"] = "kat-iq4xs-160k"
        with open(pg, "w", encoding="utf-8") as f:
            json.dump(g2, f)
        bad, _ = check(pb, pg)
        if bad:
            print("ОТКАЗ: корректный конфиг отвергнут: %s" % bad)
            return 1
        g3 = json.loads(json.dumps(g2))
        g3["argv"] = []   # лишний ключ
        with open(pg, "w", encoding="utf-8") as f:
            json.dump(g3, f)
        bad, _ = check(pb, pg)
        if not any("ключи" in b for b in bad):
            print("ОТКАЗ: лишний ключ не пойман")
            return 1
    print("selftest ок: неверный ctx и лишний ключ пойманы, корректный конфиг принят")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("cfg", nargs="*")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.base or not a.cfg:
        ap.error("нужны --base и хотя бы один cfg")
    rc = 0
    for path in a.cfg:
        try:
            bad, am = check(a.base, path)
        except (OSError, ValueError) as e:
            print("%s: не читается: %s" % (path, e))
            rc = 2
            continue
        print("%s: %s" % (os.path.basename(path),
                          "ок" if not bad else "РАСХОЖДЕНИЯ: " + "; ".join(bad)))
        if bad:
            rc = 1
        else:
            print("  ctx %s, att %s, reserve %s, prefill %s, mtp %s, draft-vocab %s, port %s" % (
                am.get("--max-context"), am.get("--att-mb"), am.get("--vram-reserve-mib"),
                am.get("--prefill"), am.get("--mtp"), am.get("--draft-vocab"), load(path).get("port")))
    return rc


if __name__ == "__main__":
    sys.exit(main())
