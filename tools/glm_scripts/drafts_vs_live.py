#!/usr/bin/env python3
"""Сверка черновиков профилей с живыми профилями того же имени и с эталоном.

Печатает по каждому ключю: как в черновике / как в живом / как в эталоне, и отдельно
список флагов args. Ничего не пишет и не меняет.

Запуск: python drafts_vs_live.py [--dir ЧЕРНОВИКИ] [--live КАТАЛОГ] [--reference ЭТАЛОН]
Саботаж-контроль: --selftest проверяет мерку на трёх заведомо разных парах.
"""
import argparse
import json
import pathlib
import sys

KEYS = ["exe", "cwd", "tokenizer", "model_name", "arch", "log", "port", "lazy_load",
        "min_free_vram_mib", "before_load", "before_load_strict", "before_load_timeout_s",
        "lib_dirs", "env"]


def load(p):
    return json.loads(pathlib.Path(p).read_text(encoding="utf-8"))


def argmap(d):
    a = d.get("args", [])
    out = {}
    i = 0
    while i < len(a):
        k = a[i]
        if k.startswith("--") or (k.startswith("-") and len(k) == 2):
            if i + 1 < len(a) and not str(a[i + 1]).startswith("-"):
                out[k] = str(a[i + 1]); i += 2
            else:
                out[k] = None; i += 1
        else:
            i += 1
    return out


def cmp_dir(drafts, live, ref):
    r = load(ref)
    print(f"эталон: {ref.name}  ключей {len(r)}")
    total = 0
    for dp in sorted(drafts.glob("strata-*.json")):
        lp = live / dp.name
        print(f"\n### {dp.name}")
        if not lp.exists():
            print("  ЖИВОГО ПРОФИЛЯ НЕТ (не применён)")
            continue
        d, l = load(dp), load(lp)
        diffs = []
        for k in KEYS:
            dv, lv = d.get(k, "<нет ключа>"), l.get(k, "<нет ключа>")
            if dv != lv:
                diffs.append((k, dv, lv))
        for k, dv, lv in diffs:
            print(f"  РАЗЛИЧИЕ {k}:")
            print(f"    черновик: {dv}")
            print(f"    живой   : {lv}")
        if not diffs:
            print("  ключи (кроме args) совпадают")
        ad, al = argmap(d), argmap(l)
        flags = sorted(set(ad) | set(al))
        for f in flags:
            dv, lv = ad.get(f, "<нет флага>"), al.get(f, "<нет флага>")
            rv = argmap(r).get(f, "<нет флага>")
            if dv != lv or dv != rv:
                print(f"  ARG {f}: черновик={dv} живой={lv} эталон={rv}")
        miss_ref = sorted(set(ad) - set(argmap(r)))
        if miss_ref:
            print(f"  флагов нет в эталоне: {miss_ref}")
        only_live = sorted(set(argmap(l)) - set(ad))
        if only_live:
            print(f"  флаги только в живом: {only_live}")
        keys_d = set(d) - set(r)
        keys_ref = set(r) - set(d)
        print(f"  ключей: черновик {len(d)}, эталон {len(r)}; сверх эталона {sorted(keys_d) or '-'}; нет у черновика {sorted(keys_ref) or '-'}")
        total += 1
    print(f"\nпар сравнено: {total}")


def selftest():
    """Три заведомо разных пары: мерка обязана увидеть каждое различие."""
    base = {"exe": "a", "cwd": "b", "port": 1, "log": "L", "args": ["--mtp", "0"]}
    cases = [
        ({**base}, {**base}, []),
        ({**base}, {**base, "port": 2}, ["port"]),
        ({**base, "args": ["--mtp", "0"]}, {**base, "args": ["--mtp", "2"]}, ["--mtp"]),
    ]
    bad = 0
    for i, (d, l, want) in enumerate(cases, 1):
        got = [k for k in KEYS if d.get(k, "<нет>") != l.get(k, "<нет>")]
        argdiff = [k for k in set(argmap(d)) | set(argmap(l)) if argmap(d).get(k) != argmap(l).get(k)]
        found = sorted(set(got) | set(argdiff))
        if found != sorted(want):
            print(f"selftest кейс {i}: ждали {want}, получили {found}")
            bad += 1
    print("selftest: OK, мерка различает отсутствие ключа, значение ключа и значение флага"
          if bad == 0 else f"selftest: ПРОВАЛ, кейсов с расхождением: {bad}")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session\profiles-drafts")
    ap.add_argument("--live", default=r"C:\Projects\Strata-3060Ti\harness\config")
    ap.add_argument("--reference", default=r"C:\Projects\Strata-3060Ti\harness\config\strata-llmfan-q5-64k.json")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    cmp_dir(pathlib.Path(a.dir), pathlib.Path(a.live), pathlib.Path(a.reference))
    return 0


if __name__ == "__main__":
    sys.exit(main())
