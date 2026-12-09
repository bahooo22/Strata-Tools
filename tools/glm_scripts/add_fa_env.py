"""Добавить FA (и super-chunk) в env профилей Страты, сохранив остальные поля.

    python add_fa_env.py            # применить ко всем боевым профилям
    python add_fa_env.py --check    # только показать, что изменится

Профили: 64k-super, 80k, 96k-super-main-fa, 128k-super-main-fa, 160k.
FA: STRATA_Q36_FA_LAYER=all; super: STRATA_Q36_SUPER_CHUNK=4.
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti")
CFG = ROOT / "harness" / "config"
NAMES = ["strata-kat-iq4xs-64k-super", "strata-kat-iq4xs-80k",
         "strata-kat-iq4xs-96k-super-main-fa", "strata-kat-iq4xs-128k-super-main-fa",
         "strata-kat-iq4xs-160k"]
ENV = {"STRATA_Q36_FA_LAYER": "all", "STRATA_Q36_SUPER_CHUNK": "4"}
check = "--check" in sys.argv

for name in NAMES:
    path = CFG / (name + ".json")
    cfg = json.loads(path.read_text(encoding="utf-8"))
    env = dict(cfg.get("env") or {})
    env.update(ENV)
    if cfg.get("env") == env:
        print("ok      %s" % name)
        continue
    print("change  %s: env %s -> %s" % (name, cfg.get("env"), env))
    if check:
        continue
    cfg["env"] = env
    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("проверка" if check else "записано")
