"""Индекс конфигов harness: какой профиль какую модель и какое окно описывает.

Зачем: имена профилей («llmfan», «heretic», «kat») не обязаны совпадать с файлами моделей, а один и тот же
gguf может стоять в двух профилях под разными именами. Мерка печатает путь модели и окно из args, поэтому
повторы видно по хэшу пути, а не по имени профиля.

    python -X utf8 profile_model_index.py [подстрока-фильтр ...]
"""
import glob
import json
import os
import sys


def model_of(cfg):
    args = cfg.get("args")
    if isinstance(args, dict):
        for k in ("model", "m", "-m"):
            if k in args:
                return str(args[k])
        return ""
    if isinstance(args, list):
        flag = None
        for i, a in enumerate(args):
            if a in ("-m", "--model") and i + 1 < len(args):
                flag = args[i + 1]
        if flag:
            return flag
        for a in args:
            if str(a).lower().endswith(".gguf"):
                return str(a)
    return str(cfg.get("model", ""))


def ctx_of(cfg):
    seq = list(cfg.get("args") or [])
    for i, a in enumerate(seq):
        if str(a) in ("--max-context", "-c", "--ctx-size") and i + 1 < len(seq):
            return str(seq[i + 1])
    return str(cfg.get("ctx", ""))


def main(argv):
    root = r"C:\Projects\Strata-3060Ti\harness"
    rows = []
    for path in sorted(glob.glob(root + r"\config\*.json")):
        try:
            cfg = json.load(open(path, encoding="utf-8"))
        except Exception as exc:                                    # noqa: BLE001
            print("НЕ ЧИТАЕТСЯ %s: %s" % (os.path.basename(path), exc))
            continue
        rows.append((os.path.basename(path), model_of(cfg), ctx_of(cfg)))
    wanted = [a for a in argv if not a.startswith("-")]
    by_model = {}
    for name, model, ctx in rows:
        if wanted and not any(w.lower() in (name + " " + model).lower() for w in wanted):
            continue
        by_model.setdefault(model, []).append((name, ctx))
    for model in sorted(by_model, key=lambda m: (m == "", m)):
        print("== %s" % (model or "(модель не указана в профиле)"))
        for name, ctx in by_model[model]:
            print("   %-42s ctx=%s" % (name, ctx or "?"))
    print("профилей всего: %d, разных моделей: %d" % (len(rows), len(by_model)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
