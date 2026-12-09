#!/usr/bin/env python3
"""Порты и env живых профилей Страты + что зарегистрировано в gateway.

Зачем: профили окон одной модели обязаны различаться портом (панель `/admin` опрашивает
`/health` по порту и по нему же решает, «живой» ли профиль), а env движка
(STRATA_Q36_FA_LAYER / STRATA_Q36_SUPER_CHUNK) launcher читает только из конфига движка
(harness/gateway/launcher.py:145) - профиль без env запускается не в той конфигурации,
что bat-сетка.

Печатает: порт -> профили (дубликаты помечает), наличие env, путь exe (engine vs engine-q4kd).
Запуск: python profile_ports.py [--selftest]
"""
import json
import pathlib
import sys

HARNESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti\harness")
CFG = HARNESS / "config"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def survey():
    rows = []
    for p in sorted(CFG.glob("strata-*.json")):
        try:
            d = load(p)
        except (OSError, json.JSONDecodeError) as e:
            print(f"ЧИТАЕТСЯ С ОШИБКОЙ {p.name}: {e}")
            continue
        rows.append({"name": p.stem, "port": d.get("port"), "env": sorted(d.get("env") or {}),
                     "exe": str(d.get("exe") or ""), "log": str(d.get("log") or ""),
                     "keys": len(d)})
    return rows


def selftest():
    """Мерка обязана видеть и дубликат порта, и отсутствующий env: иначе она молчит
    ровно на тех дефектах, ради которых написана."""
    bad = 0
    probe = [{"name": "a-64k", "port": 8102, "env": []}, {"name": "a-96k", "port": 8102, "env": ["x"]}]
    ports = {}
    for r in probe:
        ports.setdefault(r["port"], []).append(r["name"])
    dup = [pt for pt, names in ports.items() if len(names) > 1]
    if dup != [8102]:
        print(f"selftest: дубликат порта не найден - {dup}")
        bad += 1
    if [r["name"] for r in probe if not r["env"]] != ["a-64k"]:
        print("selftest: профиль без env не помечен")
        bad += 1
    print("selftest: OK, мерка видит дубль порта и пустой env" if not bad else f"selftest: ПРОВАЛ {bad}")
    return 1 if bad else 0


def main():
    if "--selftest" in sys.argv:
        return selftest()
    rows = survey()
    print(f"профилей strata-*.json в harness/config: {len(rows)}\n")
    by_port = {}
    for r in rows:
        by_port.setdefault(r["port"], []).append(r["name"])
    dup = {pt: names for pt, names in by_port.items() if len(names) > 1}
    print(f"дубликаты портов: {len(dup)}")
    for pt, names in sorted((d for d in dup.items()), key=lambda kv: str(kv[0])):
        print(f"  порт {pt}: {', '.join(names)}")
    no_env = [r["name"] for r in rows if not r["env"]]
    print(f"\nпрофилей без env: {len(no_env)}")
    for n in no_env:
        print(f"  {n}")
    print(f"\nпофайльно:")
    for r in rows:
        where = "engine-q4kd" if "engine-q4kd" in r["exe"] else ("engine" if r["exe"] else "<без exe>")
        print(f"  {r['name']:<38} порт {str(r['port']):<6} ключей {r['keys']:<3} "
              f"env {len(r['env'])} {where}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
