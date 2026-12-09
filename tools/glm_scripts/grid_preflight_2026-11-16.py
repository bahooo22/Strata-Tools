"""Префлайт сетки max-контекста: чем мерить, где бинарники, какие профили живые, чего не хватает.

    python grid_preflight_2026-11-16.py            # сводка + вердикт
    python grid_preflight_2026-11-16.py --selftest # контрольные входы (битый exe, живой exe)

Носитель только читает: ничего не создаёт и не правит, кроме временного лога в E:\\tmp.
Задача - ответить ТРЁМ вопросам перед прогонами, чтобы не снять цифры со старого движка:

1. Где лежат бинарники НОВОЙ сборки (mtime/размер/BUILD.json/strata_kq.dll рядом) и какой из них
   указывает `exe` в профилях harness. Профиль с отсутствующим exe - не «точка не снята», а
   «измерение не состоялось»: serve.server не поднимет движок.
2. Матрица «семейство x окно» по фактическим моделям на D: - какие профили есть, на какую модель
   они смотрят, для каких точек профиля нет вовсе.
3. Первый гейт любого живого замера: занятость VRAM, свободная RAM, слушаются ли порты серии.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import shutil
import subprocess
import sys

HARNESS = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness")
CONFIG = HARNESS / "config"
ENGINE = pathlib.Path(r"C:\Projects\Strata-3060Ti\engine")
D_MODELS = pathlib.Path(r"D:\Strata\models")
WINDOWS = ["64k", "80k", "96k", "128k", "160k"]

# Кандидаты на «чем мерим»: новые сборки сборочного сеанса + старые деревья стенда.
CANDIDATES = [
    pathlib.Path(r"F:\tmp\sync1622-build-strata"),
    pathlib.Path(r"F:\tmp\sync1622-build-llama\bin"),
    ENGINE / "build-q3",
    ENGINE / "build-kit-portable",
    pathlib.Path(r"F:\tmp\sync1613-stage"),
]


def sh(*cmd: str) -> str:
    try:
        p = subprocess.run(list(cmd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           encoding="utf-8", errors="replace", timeout=60)
        return p.stdout
    except (OSError, subprocess.TimeoutExpired) as exc:
        return "ERROR: %s" % exc


def stamp(p: pathlib.Path) -> str:
    if not p.exists():
        return "НЕТ"
    st = p.stat()
    import datetime as dt
    return "%d Б @ %s" % (st.st_size, dt.datetime.fromtimestamp(st.st_mtime).strftime("%m-%d %H:%M"))


def profile_summary(path: pathlib.Path) -> dict:
    txt = path.read_text(encoding="utf-8", errors="replace")
    try:
        cfg = json.loads(txt)
    except json.JSONDecodeError as exc:
        return {"name": path.stem, "broken_json": str(exc)}
    args = cfg.get("args", [])

    def arg(flag):
        return args[args.index(flag) + 1] if flag in args and args.index(flag) + 1 < len(args) else None

    return {"name": path.stem, "exe": cfg.get("exe", ""), "native": arg("--native"),
            "ctx": arg("--max-context"), "port": cfg.get("port"), "log": cfg.get("log", ""),
            "tokenizer": cfg.get("tokenizer", ""), "env": cfg.get("env") or {},
            "before_load": cfg.get("before_load", "")}


def family_window(name: str) -> tuple[str, str]:
    m = re.match(r"strata-(?P<fam>.+?)-(?P<w>\d+k)$", name)
    if m:
        return m.group("fam"), m.group("w")
    m2 = re.match(r"strata-(?P<fam>.+)$", name)
    return (m2.group("fam"), "-") if m2 else (name, "-")


def build_matrices(profiles: list[dict]) -> dict:
    """семейство -> окно -> профиль, плюс какие exe у профилей families ссылаются на битый путь"""
    grid: dict[str, dict[str, str]] = {}
    for pr in profiles:
        fam, w = family_window(pr["name"])
        grid.setdefault(fam, {})[w] = pr["name"]
    return grid


def arg_pairs(args: list[str]) -> dict:
    """`--flag значение` -> {flag: значение}; флаги без значения (нет следующей строки) не ловим."""
    return {args[i].lstrip("-"): args[i + 1] for i in range(0, len(args) - 1) if args[i].startswith("-")}


def dump_families(family_pat: str) -> int:
    """Полный разбор профилей выбранных семейств: аргументы по окнам - из чего генерировать прогон."""
    rx = re.compile(family_pat)
    rows = []
    for p in sorted(CONFIG.glob("strata-*.json")):
        fam, w = family_window(p.stem)
        if not rx.search(fam):
            continue
        cfg = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        args = cfg.get("args", [])
        kv = arg_pairs(args)
        rows.append((fam, w, p.stem, kv, cfg))
    for fam, w, stem, kv, cfg in sorted(rows):
        native = kv.get("native", "")
        interesting = {k: v for k, v in kv.items() if k in
                       ("max-context", "prefill", "kv-type", "att-mb", "vram-reserve-mib", "mtp",
                        "chunk", "batch", "draft-vocab")}
        g = lambda k, d="-": str(interesting.get(k, d))
        env = cfg.get("env") or {}
        print(f"{stem:<34} ctx={g('max-context'):<7} "
              f"att={g('att-mb'):<4} res={g('vram-reserve-mib'):<5} "
              f"kv={g('kv-type'):<5} mtp={g('mtp'):<2} "
              f"pf={g('prefill'):<5} SUPER={env.get('STRATA_Q36_SUPER_CHUNK', '-')} "
              f"FA={env.get('STRATA_Q36_FA_LAYER', '-')} port={cfg.get('port')} "
              f"tok={pathlib.Path(cfg.get('tokenizer', '.')).parent.name:<18} "
              f"model={pathlib.Path(native).name if native else '-'} "
              f"exists={'Y' if native and pathlib.Path(native).is_file() else 'N'} "
              f"graph={'no' if '--no-graph' in cfg.get('args', []) else 'yes'} "
              f"gate={cfg.get('before_load', '')[-6:]}")
    print(f"\n  всего строк: {len(rows)}")
    return 0


def templates() -> int:
    """Какой пакованный chat_template совпадает с шаблоном внутри модели (для нового семейства).

    serve подставляет `tokenizer` из пачки поверх собственного токенизатора gguf; для модели, под
    которую пачки нет, надо знать - кладём тот, что совпадает, иначе не кладём вовсе.
    """
    sys.path.insert(0, r"C:\Projects\Strata-3060Ti\engine\tools")
    from gguf_reader import GGUFFile  # noqa: E402
    import hashlib

    def h(s: str) -> str:
        return hashlib.sha1(s.encode("utf-8")).hexdigest()[:12]

    packs = {}
    for jinja in sorted(pathlib.Path(r"D:\Strata\packs").glob("*/tokenizer/chat_template.jinja")):
        raw = jinja.read_text(encoding="utf-8")
        packs[h(raw)] = packs.get(h(raw), []) + [jinja.parts[-3]]
    print("пачки (sha1 строки шаблона -> паки):")
    for digest, names in sorted(packs.items()):
        print(f"  {digest}  {', '.join(names)}")
    print("\nмодели на D: (шаблон внутри gguf):")
    for g in sorted(D_MODELS.rglob("*.gguf")):
        try:
            tpl = GGUFFile(g).metadata.get("tokenizer.chat_template", "")
        except (ValueError, OSError) as exc:
            print(f"  {g.name}: НЕ ПРОЧИТАНО - {exc}")
            continue
        match = ", ".join(packs.get(h(tpl), ["НЕТ СОВПАДЕНИЯ НИ С ОДНОЙ ПАЧКОЙ"]))
        print(f"  {h(tpl)}  {g.name}  ->  {match}")
    return 0


BAT_RE = {
    "server": re.compile(r'set "SERVER=([^"]+)"'),
    "model": re.compile(r'set "MODEL=([^"]+)"'),
    "ctx": re.compile(r"-c\s+(\d+)"),
    "ncmoe": re.compile(r"--n-cpu-moe\s+(\d+)"),
    "ub": re.compile(r"-ub\s+(\d+)"),
    "b": re.compile(r"-b\s+(\d+)"),
    "port": re.compile(r"--port\s+(\d+)"),
}


def llama_bats() -> int:
    """Матрица llama-ноги из первичника: каждый батник -> модель, окно, ncmoe, ub и живость пути."""
    rows = []
    for bat in sorted((HARNESS / "scripts").glob("run_llama_*.bat")):
        # %ROOT% в батнике = каталог самого батника с ".." (harness), %~dp0 - каталог батника.
        txt = bat.read_text(encoding="utf-8", errors="replace").replace("%ROOT%", str(bat.parent / ".."))
        get = lambda k: (BAT_RE[k].search(txt) or [None, "-"])[1]
        # .resolve() убирает `..` из пути; строковая замена `\..\` на `\` путь и портила.
        server = str(pathlib.Path(get("server")).resolve()) if get("server") != "-" else "-"
        model = get("model")
        rows.append((bat.name, model, get("ctx"), get("ncmoe"), get("ub"), get("b"),
                     "Y" if server != "-" and pathlib.Path(server).is_file() else "N",
                     "Y" if model != "-" and pathlib.Path(model).is_file() else "N"))
    print(f"{'батник':<40} {'модель':<44} ctx    ncmoe ub   b    exe  model")
    for r in rows:
        print(f"{r[0]:<40} {pathlib.Path(r[1]).name if r[1] != '-' else '-':<44} "
              f"{r[2]:<6} {r[3]:<5} {r[4]:<4} {r[5]:<4} {r[6]:<4} {r[7]}")
    print(f"\n  всего батников: {len(rows)} | с битым путём к llama-server: "
          f"{sum(1 for r in rows if r[6] == 'N')} | с отсутствующей моделью: "
          f"{sum(1 for r in rows if r[7] == 'N')}")
    seen: dict[str, list] = {}
    for bat in sorted((HARNESS / "scripts").glob("run_llama_*.bat")):
        txt = bat.read_text(encoding="utf-8", errors="replace").replace("%ROOT%", str(bat.parent / ".."))
        raw = BAT_RE["server"].search(txt)
        if raw:
            p = str(pathlib.Path(raw.group(1)).resolve())
            seen.setdefault(p, []).append(bat.name)
    print("  куда на самом деле смотрят SERVER в батниках:")
    for p, names in sorted(seen.items()):
        st = "ЕСТЬ" if pathlib.Path(p).is_file() else "БИТЫЙ"
        import datetime as dt
        extra = ""
        if pathlib.Path(p).is_file():
            extra = " @ " + dt.datetime.fromtimestamp(pathlib.Path(p).stat().st_mtime).strftime("%m-%d %H:%M")
        print(f"    {st}{extra} ({len(names)} батников): {p}")
    return 0


def run(args: argparse.Namespace) -> int:
    if args.llama_bats:
        return llama_bats()
    if args.templates:
        return templates()
    if args.dump:
        return dump_families(args.dump)
    if args.selftest:
        # Контроль меры: битый exe должен быть найден, живой - не найден.
        fake = {"name": "x", "exe": r"Q:\нет\strata-q36.exe", "native": None, "port": 1, "env": {}}
        real = {"name": "y", "exe": str(sys.executable), "native": None, "port": 2, "env": {}}
        dead = [p["exe"] for p in (fake, real) if not pathlib.Path(p["exe"]).is_file()]
        pairs = arg_pairs(["--native", "a.gguf", "--no-graph", "--att-mb", "256"])
        import hashlib
        h_ok = hashlib.sha1("abc".encode()).hexdigest()[:12] == "a9993e364706"
        sys.path.insert(0, r"C:\Projects\Strata-3060Ti\engine\tools")
        try:
            from gguf_reader import GGUFFile  # noqa: F401
            reader_ok = True
        except ImportError as exc:
            reader_ok = False
            print("  gguf_reader НЕ импортируется:", exc)
        sample = ('set "MODEL=D:\\a\\m.gguf"\n"%SERVER%" -m x -c 131072 --n-cpu-moe 33 ^\n'
                  '  -ctk q4_0 -fa on -ub 8192 -b 2048 --port 8081\n')
        # Контроль разбора пути из `%ROOT%\..\`: `..` обязан схлопываться resolve()'ом, иначе
        # живой exe считается битым (дефект первой редакции этой меры).
        resolved = str(pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\..\llama-master"
                                    r"\build-master\bin\llama-server.exe").resolve())
        bat_ok = ((BAT_RE["ctx"].search(sample) or [None, "-"])[1] == "131072"
                  and (BAT_RE["ncmoe"].search(sample) or [None, "-"])[1] == "33"
                  and (BAT_RE["ub"].search(sample) or [None, "-"])[1] == "8192"
                  and (BAT_RE["model"].search(sample) or [None, "-"])[1].endswith("m.gguf")
                  and resolved.lower() == r"c:\projects\strata-3060ti\llama-master\build-master\bin\llama-server.exe"
                  and pathlib.Path(resolved).is_file())
        parse_ok = (pairs.get("native") == "a.gguf" and pairs.get("att-mb") == "256"
                    and pairs.get("no-graph") == "--att-mb" and h_ok and reader_ok and bat_ok)
        ok = dead == [fake["exe"]] and parse_ok
        print("selftest:", "ok" if ok else "FAIL", "| битых ловится:", len(dead), "из 1 ожидаемых",
              "| разбор аргументов/хэш/ридер/батника:", parse_ok)
        return 0 if ok else 1

    print("== 1. чем мерим: кандидаты бинарников ==")
    for d in CANDIDATES:
        if not d.exists():
            print(f"  {d}: каталога нет")
            continue
        row = [f"  {d}:"]
        for f in ("strata-q36.exe", "strata.exe", "llama-server.exe", "ggml-cuda.dll",
                  "strata_kq.dll", "llama.dll"):
            p = d / f
            if p.exists():
                row.append(f"{f}={stamp(p)}")
        bj = d / "BUILD.json"
        if bj.exists():
            try:
                row.append("BUILD.json version=%s" % json.loads(bj.read_text(encoding="utf-8")).get("version"))
            except json.JSONDecodeError:
                row.append("BUILD.json неразбираем")
        print(" ".join(row) if len(row) > 1 else f"  {d}: ни одного контрольного файла")

    print("\n== 2. профили harness ==")
    paths = sorted(CONFIG.glob("strata-*.json"))
    profiles = [profile_summary(p) for p in paths]
    bad_json = [pr for pr in profiles if "broken_json" in pr]
    exe_set: dict[str, list[str]] = {}
    for pr in profiles:
        if "broken_json" in pr:
            continue
        exe_set.setdefault(pr["exe"], []).append(pr["name"])
    print(f"  профилей: {len(paths)} | неразбираемый JSON: {len(bad_json)}")
    for exe, names in sorted(exe_set.items()):
        state = "ЕСТЬ" if pathlib.Path(exe).is_file() else "БИТЫЙ (движка нет на диске)"
        extra = ""
        kq = pathlib.Path(exe).parent / "strata_kq.dll"
        if pathlib.Path(exe).is_file():
            extra = " | strata_kq.dll рядом: %s" % ("есть" if kq.exists() else "НЕТ (MMQ-ветка молчит)")
        print(f"  exe {state}{extra}: {len(names)} профилей")
        print(f"      {exe}")
    dead_native = [pr for pr in profiles if pr.get("native") and not pathlib.Path(pr["native"]).is_file()]
    print(f"  профилей с отсутствующей --native: {len(dead_native)}")
    for pr in sorted(dead_native, key=lambda x: x["name"])[:12]:
        print(f"      {pr['name']} -> {pr['native']}")

    print("\n== 3. модели на D: и матрица семейств ==")
    d_files: dict[str, pathlib.Path] = {}
    for g in sorted(D_MODELS.rglob("*.gguf")):
        d_files[g.name] = g
        print(f"  {g.name}: {g.stat().st_size} Б")
    grid = build_matrices([pr for pr in profiles if "broken_json" not in pr])
    print("\n  окно\\семейство: " + " | ".join(sorted(grid)))
    for w in WINDOWS:
        print(f"   {w:>5}: " + " | ".join(f"{fam}:{grid[fam].get(w, '-')}" for fam in sorted(grid)))
    print("\n  профили вне рамки окон (not in 64k..160k): " +
          ", ".join(sorted({f"{fam}:{','.join(sorted(ws))}" for fam, ws in grid.items()
                            if set(ws) - set(WINDOWS)})) or "  (нет)")

    print("\n  какие семейства смотрят на модели с D::")
    for pr in sorted([p for p in profiles if p.get("native")], key=lambda x: x["name"]):
        if not pathlib.Path(pr["native"]).is_file():
            continue
        if "D:\\" not in pr["native"].upper().replace("/", "\\") and "D:/" not in pr["native"]:
            continue
        fam, w = family_window(pr["name"])
        print(f"      {pr['name']:<44} {w:<6} {pathlib.Path(pr['native']).name}")

    print("\n== 4. первый гейт: VRAM / RAM / порты / master.txt ==")
    apps = sh("nvidia-smi", "--query-compute-apps=pid,used_memory",
              "--format=csv,noheader,nounits").strip()
    print(f"  compute-процессы: {apps if apps else 'нет (карта свободна)'}")
    free_b = shutil.disk_usage(r"C:\Projects").free
    print(f"  C: свободно {free_b / 2**30:.1f} ГиБ | D: свободно "
          f"{shutil.disk_usage(str(D_MODELS)).free / 2**30:.1f} ГиБ")
    ram = re.search(r"\b(\d{9,})\b", sh("wmic", "ComputerSystem", "get", "TotalPhysicalMemory",
                                        "/format:value"))
    print(f"  RAM всего: {int(ram.group(1)) / 2**30:.1f} ГиБ" if ram else "  RAM всего: НЕ ИЗМЕРЕНО (зонд не ответил)")
    ports = sorted({p["port"] for p in profiles if isinstance(p.get("port"), int)})
    listening = []
    out = sh("netstat", "-ano", "-p", "tcp")
    for port in ports:
        if re.search(r":%d\s+.*LISTENING" % port, out):
            listening.append(port)
    print(f"  портов в профилях: {len(ports)} | слушается сейчас: {listening or 'ничего'}")
    master = pathlib.Path(r"E:\tmp\master.txt")
    print(f"  master.txt: {stamp(master) if master.exists() else 'НЕТ - точку снять нельзя'}")

    print("\n== 5. вердикт ==")
    broken_exe = [exe for exe in exe_set if not pathlib.Path(exe).is_file()]
    if broken_exe:
        print("  БЛОКЕР: %d путь(ей) exe не существуют -> %s" % (len(broken_exe), ", ".join(broken_exe)))
        print("  Решение (без правки harness/config): генерировать прогонные профили в E:\\tmp "
              "с exe новой сборки - live_strata.py принимает путь к json вне репы.")
    else:
        print("  exe профилей живые.")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--dump", metavar="REGEX", help="полный разбор профилей семейств по регэкспу")
    ap.add_argument("--templates", action="store_true",
                    help="какая пачка токенизатора совпадает с шаблоном внутри моделей на D:")
    ap.add_argument("--llama-bats", action="store_true",
                    help="матрица llama-ноги из батников harness/scripts")
    sys.exit(run(ap.parse_args()))
