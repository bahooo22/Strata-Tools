#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Инвентарь трёх поверхностей зависимости strata от llama.cpp по сборочным деревьям.

Зачем: вердикт по compat-порту MMQ нельзя писать на словах «почти всё не участвует».
Надо тремя числами развести: (1) что strata реально компилирует из llama.cpp, (2) что
заморожено ручным портом (свои файлы движка, которые никто из апстрима не обновляет),
(3) что из головы не участвует вообще. Источник истины - compile_commands.json дерева:
он перечисляет ровно те единицы перевода, которые сборка поставила в работу.

Поверхности считаются по префиксу пути единицы перевода относительно двух корней:
корня движка (engine) и корня ggml (STRATA_GGML_DIR из CMakeCache того же дерева).
Всё, что лежит вне обоих корней, попадает в «прочее» и печатается списком - это сигнал
сломанной классификации, а не категория.

rc: 0 - обе классификации состоялись; 1 - дерева/базы нет, база пуста или осталась
неклассифицированная единица; 2 - --selftest не прошёл.
"""
from __future__ import annotations
import argparse
import json
import pathlib
import sys

TREE_PIN = r"F:\tmp\sync1622-build-strata"
TREE_V2 = r"C:\Projects\Strata-3060Ti\engine-v2\build-api-v2"
# 18.11: пин-дерево F:\tmp\sync1622-build-strata сконфигурировано на копию llama-3cf, которой
# на диске уже нет. Вендорный пин того же содержания живёт в движке (коммит 463940282),
# подстановка проверяется по именам записанных единиц перевода - см. блок «подмена корня».
GGML_PIN_SUBSTITUTE = r"C:\Projects\Strata-3060Ti\engine\third_party\strata-llama"
CACHE_KEYS = ("STRATA_GGML_DIR", "CMAKE_HOME_DIRECTORY")


def parse_cache(text: str) -> dict[str, str]:
    """Значения ключей из CMakeCache по формату КЛЮЧ:ТИП=ЗНАЧЕНИЕ."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        for key in CACHE_KEYS:
            if line.startswith(key + ":"):
                out[key] = line.split("=", 1)[1].strip()
    return out


def read_cache(tree: pathlib.Path) -> dict[str, str]:
    f = tree / "CMakeCache.txt"
    if not f.is_file():
        return {}
    return parse_cache(f.read_text(encoding="utf-8", errors="replace"))


def load_tus(tree: pathlib.Path) -> list[str]:
    """Единицы перевода дерева из compile_commands.json (файл пишет сам CMake)."""
    rows = json.loads((tree / "compile_commands.json").read_text(encoding="utf-8", errors="replace"))
    return [str(pathlib.PurePath(r["file"]).as_posix()) for r in rows]


def classify(tus: list[str], engine_root: str, ggml_root: str) -> dict[str, list[str]]:
    buckets: dict[str, list[str]] = {"engine": [], "ggml": [], "generated": [], "other": []}
    e, g = engine_root.rstrip("/").lower(), ggml_root.rstrip("/").lower()
    for t in tus:
        low = t.lower()
        if "/ggml-tq-overlay/" in low or "\\ggml-tq-overlay\\" in low or "tq_overlay" in low:
            buckets["generated"].append(t)
        elif low.startswith(e + "/"):
            buckets["engine"].append(t)
        elif low.startswith(g + "/"):
            buckets["ggml"].append(t)
        else:
            buckets["other"].append(t)
    return {k: sorted(v) for k, v in buckets.items()}


def surface_of(path: str, root: str) -> str:
    """Путь внутри корня - это и есть поверхность (src/kernels, ggml/src/ggml-cuda, ...)."""
    rel = path[len(root):].strip("/")
    return rel.rsplit("/", 1)[0] if "/" in rel else "."


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree-pin", default=TREE_PIN)
    ap.add_argument("--tree-v2", default=TREE_V2)
    ap.add_argument("--ggml-pin", default=GGML_PIN_SUBSTITUTE,
                    help="чем подменять записанный в пин-дереве ggml-корень, если его нет на диске "
                         "(18.11: копия llama-3cf удалена, вендорный пин живёт в движке)")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        return selftest()

    report = {}
    for name, raw in (("pin", args.tree_pin), ("v2", args.tree_v2)):
        tree = pathlib.Path(raw)
        cache = read_cache(tree)
        home = cache.get("CMAKE_HOME_DIRECTORY", "")
        ggml = cache.get("STRATA_GGML_DIR", "")
        if not home or not ggml:
            print(f"ОТКАЗ: в {tree} нет CMAKE_HOME_DIRECTORY или STRATA_GGML_DIR в CMakeCache")
            return 1
        if not (tree / "compile_commands.json").is_file():
            print(f"ОТКАЗ: нет compile_commands.json в {tree}")
            return 1
        tus = load_tus(tree)
        if not tus:
            print(f"ОТКАЗ: пустая база единиц перевода в {tree}")
            return 1
        b = classify(tus, pathlib.PurePath(home).as_posix(), pathlib.PurePath(ggml).as_posix())
        report[name] = {"tree": str(tree), "engine_home": home, "ggml_dir": ggml,
                        "total": len(tus), "buckets": b}
        if b["other"]:
            print(f"ОТКАЗ: {name} - {len(b['other'])} единиц не классифицировано, первые:")
            for t in b["other"][:5]:
                print("   ", t)
            return 1

    for name in ("pin", "v2"):
        r = report[name]
        print(f"\n=== {name}: {r['tree']}")
        print(f"    корень движка {r['engine_home']}")
        print(f"    ggml          {r['ggml_dir']}")
        print(f"    единиц перевода: {r['total']}")
        for k in ("engine", "ggml", "generated"):
            print(f"    {k:<10} {len(r['buckets'][k])}")
        # Подразбиение обеих поверхностей по каталогам: «что именно из головы компилируется»
        for bucket in ("engine", "ggml"):
            root = pathlib.PurePath({"engine": r["engine_home"], "ggml": r["ggml_dir"]}[bucket]
                                    ).as_posix().rstrip("/")
            surf: dict[str, int] = {}
            for t in r["buckets"][bucket]:
                key = surface_of(t, root)
                surf[key] = surf.get(key, 0) + 1
            print(f"    поверхности {bucket}:")
            for k, v in sorted(surf.items(), key=lambda kv: (-kv[1], kv[0]))[:8]:
                print(f"      {v:>3}  {k}")

    # Разница составов: что появилось/исчезло в v2 относительно пина (по относительному пути)
    def rel_set(name: str, bucket: str) -> set[str]:
        r = report[name]
        roots = {"engine": r["engine_home"], "ggml": r["ggml_dir"], "generated": ""}
        root = roots[bucket]
        if not root:
            return {pathlib.PurePath(t).name for t in r["buckets"][bucket]}
        pre = pathlib.PurePath(root).as_posix().rstrip("/")
        return {t[len(pre):].strip("/") for t in r["buckets"][bucket]}

    for bucket in ("engine", "ggml", "generated"):
        a, b = rel_set("pin", bucket), rel_set("v2", bucket)
        print(f"\n=== состав {bucket}: пин {len(a)} / v2 {len(b)}")
        for t in sorted(b - a)[:10]:
            print(f"    + только в v2: {t}")
        for t in sorted(a - b)[:10]:
            print(f"    - только в пин: {t}")

    # Поверхность «не участвует»: CUDA-файлы головы, которых нет в TU дерева.
    # Считается РЕКУРСИВНО: в корне ggml-cuda лежат ядра (не компилируются), а в
    # template-instances - инстансы mmq/mmvq, которые как раз компилируются. Нерекурсивный
    # glob дал бы «0 компилируется» и ложный вывод, что CUDA из головы не нужна вовсе.
    for name in ("pin", "v2"):
        root = pathlib.Path(report[name]["ggml_dir"])
        cuda_dir = root / "ggml" / "src" / "ggml-cuda"
        if not cuda_dir.is_dir():
            cuda_dir = root / "src" / "ggml-cuda"
        if not cuda_dir.is_dir():
            # Записанного корня нет на диске: для пина это ожидаемо (копия llama-3cf удалена),
            # подставляем вендорный пин и ОБЯЗАНЫ подтвердить, что он тот же по составу имён.
            if name != "pin":
                print(f"\n=== {name}: ОТКАЗ - нет каталога {cuda_dir}, числа не сняты")
                return 1
            cuda_dir = pathlib.Path(args.ggml_pin) / "ggml" / "src" / "ggml-cuda"
            if not cuda_dir.is_dir():
                print(f"\n=== pin: ОТКАЗ - подмены {cuda_dir} тоже нет")
                return 1
            recorded = {pathlib.PurePath(t).name for t in report["pin"]["buckets"]["ggml"]}
            src_root = cuda_dir.parent.parent          # .../ggml/src
            present = {p.name for p in src_root.rglob("*")
                       if p.suffix in (".cu", ".cpp", ".c")}
            missing = sorted(recorded - present)
            print(f"\n=== pin: записанный корень {root} отсутствует, подмена {args.ggml_pin}")
            print(f"    сверка имён записанных единиц с подменой "
                  f"(все исходники .../ggml/src, всего {len(present)}): "
                  f"записано {len(recorded)}, не найдено {len(missing)}")
            if missing:
                for t in missing[:8]:
                    print("    ПРОПУСК:", t)
                print("    ОТКАЗ: подменный корень не тот же по составу")
                return 1
        all_cuda = sorted(p for p in cuda_dir.rglob("*.cu"))
        compiled = {pathlib.PurePath(t).name for t in report[name]["buckets"]["ggml"]}
        groups: dict[str, list[int]] = {}
        for p in all_cuda:
            rel = p.parent.name if p.parent != cuda_dir else "."
            g = groups.setdefault(rel, [0, 0])
            g[0] += 1
            g[1] += 1 if p.name in compiled else 0
        used = sum(g[1] for g in groups.values())
        print(f"\n=== {name} ggml-cuda (рекурсивно): файлов {len(all_cuda)}, "
              f"компилируется {used}, не участвует {len(all_cuda) - used}")
        if not all_cuda:
            print(f"    ОТКАЗ: нет каталога {cuda_dir} - числа не сняты")
            return 1
        for rel, (total, cnt) in sorted(groups.items(), key=lambda kv: -kv[1][0])[:6]:
            print(f"    {rel:<20} всего {total:>3}  компилируется {cnt}")
        unused = [p.name for p in all_cuda if p.name not in compiled]
        print("    примеры не участвующих:", ", ".join(unused[:12]))
        # Список компилируемых инстансов - это и есть ответ на «что strata берёт из головы»:
        # имена несут квант и путь (mmq = prefill, mmvq = decode).
        used_names = sorted(p.name for p in all_cuda if p.name in compiled)
        print(f"    компилируемые CUDA-инстансы ({len(used_names)}):", ", ".join(used_names))

    # Заморожено ручным портом: свои файлы движка с маркерами порта
    port_keys = ("native_mmvq", "strata_mmq", "mmq_kq", "tq_overlay", "strata_kq")
    ported = sorted({pathlib.PurePath(t).name for k in ("engine", "generated")
                     for t in report["v2"]["buckets"][k]
                     if any(p in pathlib.PurePath(t).name.lower() for p in port_keys)})
    print(f"\n=== носители ручного порта в v2: {len(ported)}")
    for t in ported:
        print("   ", t)
    return 0


def selftest() -> int:
    """Саботаж-контроль: классификация обязана различать причины, а не молча всё сваливать."""
    ok = True
    tus = ["C:/eng/src/kernels/a.cu", "C:/lg/ggml/src/ggml-cuda/mmq.cu",
           "C:/eng/build-x/ggml-tq-overlay/tq_0.cu", "D:/else/b.cpp"]
    b = classify(tus, "C:/eng", "C:/lg")
    checks = {
        "engine": len(b["engine"]) == 1 and b["engine"][0].endswith("a.cu"),
        "ggml": len(b["ggml"]) == 1 and b["ggml"][0].endswith("mmq.cu"),
        "generated": len(b["generated"]) == 1,
        "other_не_терется": len(b["other"]) == 1 and b["other"][0].endswith("b.cpp"),
    }
    # Префикс не должен ловить «похожий» корень: C:/engine2 не есть C:/engine
    b2 = classify(["C:/engine2/x/y.cpp"], "C:/engine", "C:/lg")
    checks["префикс_строго_по_слешу"] = len(b2["other"]) == 1
    # Windows-регистр в путях реален: C:/Eng и C:/eng - один и тот же корень
    checks["регистр_пути"] = len(classify(["C:/ENG/src/a.cpp"], "C:/eng", "C:/lg")["engine"]) == 1
    # Поверхность считается от корня, а не по имени файла
    checks["surface"] = surface_of("C:/eng/src/kernels/a.cu", "C:/eng") == "src/kernels"
    # Разбор CMakeCache: оба типа значений и без пробелов вокруг «=»
    c = parse_cache("STRATA_GGML_DIR:PATH=C:/lg\n# комментарий\n"
                    "CMAKE_HOME_DIRECTORY:INTERNAL=C:/eng/\n")
    checks["cache_оба_ключа"] = (c.get("STRATA_GGML_DIR") == "C:/lg"
                                 and c.get("CMAKE_HOME_DIRECTORY") == "C:/eng/")
    checks["cache_не_берёт_комментарий"] = "комментарий" not in "".join(c.values())
    for k, v in checks.items():
        print(f"  {'OK  ' if v else 'FAIL'} {k}")
        ok = ok and bool(v)
    print("selftest:", "зелёный" if ok else "ОТКАЗ")
    return 0 if ok else 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
