"""Косвенная проверка механики (runbook §3, вариант «разбор без q4km»): тот же вход - два прогона с SSD.

q4km-прогон отложен словом пользователя 18.11, поэтому пару 04.11 не восстанавливаем; вместо неё
снимаем тот же класс явления на модели, которая уже легальна (D: SSD): два прогона одного входа с
флагами замороженной пары. Ход 1 обязан дать bit-identical sha - значит любая дельта pp между
прогонами описывается состоянием прогона, а не кодом, и ровно этот класс объясняет -19,76 %.

Режимы: по умолчанию и с --preflight - только врата и носитель; --run - врата, два прогона, сводка.
--run без зелёных врат не стартует. `--bin`/`--model`/`--ncmoe`/`--ctx`/`--ub` задают, чем именно
и в каком окне снимаем.

Правка 18.11 07:30 после снятой, но невалидной пары `ssd-cw` (носители
`glm/2026-11-18_session/abort0732-llama-server.log`): во-первых, `bench_dialog.py` по умолчанию
берёт `engine/third_party/llama.cpp/build/bin/llama-server.exe` - загрузчик 29.10 из
gitignored-дерева, то есть числа относились бы не к штатному носителю сборки; во-вторых, модель
heretic-Q5_K_M (23,06 ГиБ) при `-ngl 99` не влезла в 8 ГиБ VRAM, и prefill падал 53,95 -> 32,78
ток/с - прогон измерял состояние памяти, а не механику. Отсюда новый гейт 6: измеренный pp ниже
`PP_LEGAL_MIN` делает прогон невалидным (мера - сам замер, а не строка лога: штатное
`common_fit_params ... abort` 18.11 печаталось и на легальной конфигурации с pp 933).

Коды выхода: 0 - врата зелёные (и прогоны прошли в --run); 2 - врата не пройдены; 3 - носитель не
SSD; 4 - GPU или окно компиляции заняты чужим; 5 - прогон не состоялся (rc прогона != 0);
6 - прогон состоялся, но измеренный pp ниже границы легальности (замер невалиден).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import socket
import subprocess
import sys
import time

ROOT = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti")
KIT_DIR = ROOT / "engine" / "packaging" / "kit"
BENCH = ROOT / "docs" / "scripts" / "research" / "bench_dialog.py"
SERIES = ROOT / "docs" / "scripts" / "research" / "series_report.py"
TMP = pathlib.Path(r"E:\tmp")
sys.path.insert(0, str(KIT_DIR))
import detect  # noqa: E402  (после sys.path: своя сборка замера тома не пишется)

# Окно и флаги - рабочий llama-профиль 96k с D: SSD. Прежний замысел «повторить флаги
# замороженной пары q4km-96k» оказался неисполним: сама модель q4km лежит на G: HDD (приказ 18.11),
# а её размер 19,78-23,06 ГиБ при -ngl 99 не влезает в 8 ГиБ VRAM и уводит прогон в трэш
# (замер 18.11: pp 33-54). Вариант (в) плана и требует ту же механику на легальной модели.
MODEL = "D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
CTX, UB, FILL, TURNS, PORT = 98304, 4096, 92594, 2, 8898
NCMOE_DEFAULT = 32
EXE_LIVE = ROOT / "bin" / "llama-server.exe"  # штатный носитель сборки (17.11 19:00)
PP_LEGAL_MIN = 400
CARRIER_FIELDS = ("exe", "args", "model_path", "disk", "env", "engine_commit",
                  "llama_commit", "ram_free_gib")
BUSY_PROCS = ("cl.exe", "link.exe", "cmake.exe", "ninja.exe", "msbuild.exe", "nvcc.exe",
              "cicc.exe", "ptxas.exe", "llama-server.exe", "strata-q36.exe", "strata.exe")


def sh(args: list[str]) -> tuple[int, str]:
    proc = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def procs_like(names: tuple[str]) -> list[str]:
    rc, out = sh(["tasklist", "/FO", "CSV", "/NH"])
    if rc:
        return [f"tasklist rc={rc}"]
    hit = []
    for line in out.splitlines():
        low = line.lower()
        for n in names:
            if f'"{n.lower()}"' in low:
                hit.append(line.split(",")[0].strip('"'))
                break
    return hit


def gpu_state() -> str:
    rc, out = sh(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total",
                  "--format=csv,noheader"])
    return out if rc == 0 else f"nvidia-smi rc={rc}: {out}"


def read_probe(model: str, tail_mib: int = 256) -> dict:
    """Скорость чтения хвоста gguf - прямая мера состояния page cache.

    Берём последние 256 МиБ, а не голову: mmap-загрузчик читает файл сверху, поэтому probe
    головы сам прогрел бы то, что измеряем. 256 МиБ из 17,86 ГиБ - 1,4 % файла.
    """
    p = pathlib.Path(model)
    size = p.stat().st_size
    want = min(tail_mib * 2**20, size)
    start = size - want
    t0 = time.time()
    got = 0
    with p.open("rb") as fh:
        fh.seek(start)
        while got < want:
            chunk = fh.read(8 * 2**20)
            if not chunk:
                break
            got += len(chunk)
    dt = time.time() - t0
    return {"mib": round(got / 2**20, 1), "seconds": round(dt, 2),
            "mib_s": round(got / 2**20 / dt, 1) if dt else None}


def evict_cache(model: str) -> dict:
    """Вытеснение page cache чтением другого gguf с того же тома.

    Windows не умеет drop_caches; при 25 ГиБ свободной ОЗУ две модели по 17-23 ГиБ в кэше не
    помещаются, поэтому чтение наибольшего другого gguf тома и есть вытеснение. Доказательство
    состояния - отдельная мера read_probe, а не факт этого чтения. Файл обязан лежать на том же
    томе, что измеряемая модель: чтение с HDD само было бы холодным и вытесняло бы медленнее.
    """
    cur = pathlib.Path(model).resolve()
    fam = cur.parent.parent
    root = fam if fam.is_dir() else cur.parent
    best = None
    for p in root.rglob("*.gguf"):
        try:
            rp = p.resolve()
            if rp == cur:
                continue
            if best is not None and rp.stat().st_size <= best.stat().st_size:
                continue
        except OSError:
            continue
        best = rp
    if best is None:
        return {"file": None, "root": str(root), "gib": 0.0, "seconds": 0.0, "mib_s": None}
    gib = best.stat().st_size / 2**30
    t0 = time.time()
    done = 0
    with best.open("rb") as fh:
        while True:
            chunk = fh.read(32 * 2**20)
            if not chunk:
                break
            done += len(chunk)
    dt = time.time() - t0
    return {"file": str(best), "root": str(root), "gib": round(gib, 2),
            "seconds": round(dt, 1),
            "mib_s": round(done / 2**20 / dt, 1) if dt else None}



def preflight(model: str, port: int, exe: pathlib.Path = EXE_LIVE) -> int:
    print("== врата ==")
    rc_all = 0
    print(f"  стенд: {ROOT} существует={ROOT.is_dir()}")
    for label, path in (("bench_dialog.py", BENCH), ("series_report.py", SERIES),
                        ("detect.py", KIT_DIR / "detect.py"), ("master.txt", TMP / "master.txt"),
                        ("exe (носитель сборки)", exe)):
        ok = path.is_file()
        if ok:
            mt = time.strftime("%d.%m %H:%M", time.localtime(path.stat().st_mtime))
            extra = f" ({path.stat().st_size} Б, {mt})"
        else:
            extra = ""
        print(f"  {label}: {'есть' if ok else 'НЕТ'} {path}{extra}")
        if not ok:
            rc_all = 2
    m = TMP / "master.txt"
    if m.is_file():
        need = int(FILL * 3.0)
        n_chars = len(m.read_text(encoding="utf-8", errors="replace"))
        verdict = "хватит" if n_chars >= need else "НЕ хватит"
        print(f"  master.txt: символов {n_chars}, нужно fill x cpt=3.0 = {need} - {verdict}")
        if n_chars < need:
            rc_all = 2
    busy = procs_like(BUSY_PROCS)
    print(f"  чужие процессы (компиляция или серверы): {busy if busy else 'нет'}")
    if busy:
        print("  ОТКАЗ: окно компиляции либо чужой прогон активны - GPU не занимаем")
        return 4
    print(f"  GPU: {gpu_state()}")
    free_port = port_free(port)
    print(f"  порт {port}: {'свободен' if free_port else 'ЗАНЯТ'}")
    if not free_port:
        rc_all = 2
    ram = detect.probe_ram([])
    print(f"  ОЗУ: {json.dumps(ram, ensure_ascii=False)}")
    d = detect.disk_of(model)
    print(f"  носитель модели: {json.dumps(d, ensure_ascii=False)}")
    if not d or d.get("media") != "SSD":
        print("  ОТКАЗ: том под моделью не измерен как SSD (приказ 18.11)")
        return 3
    p = pathlib.Path(model)
    if not p.is_file():
        print(f"  ОТКАЗ: файл модели не найден: {p}")
        return 2
    size_gib = p.stat().st_size / 2**30
    print(f"  файл модели: {size_gib:.2f} ГиБ, свободно на томе {d.get('free_gib')} ГиБ")
    print("  ИТОГ врат: " + ("зелёные" if rc_all == 0 else f"rc={rc_all}"))
    return rc_all


def run_once(model: str, tag: str, ncmoe: int, port: int, exe: pathlib.Path,
             ctx: int = CTX, ub: int = UB) -> dict:
    """Один прогон: stdout -> JSONL-журнал, stderr -> строка носителя и текст отказа."""
    journal = TMP / f"{tag}.jsonl"
    errlog = TMP / f"{tag}.err.txt"
    cmd = [sys.executable, "-X", "utf8", str(BENCH), "--model", model, "--ctx", str(ctx),
           "--ncmoe", str(ncmoe), "--ub", str(ub), "--fill", str(FILL), "--turns", str(TURNS),
           "--port", str(port), "--tag", tag, "--bin", str(exe)]
    print(f"\n== прогон {tag} ==")
    print("  команда: " + " ".join(cmd[3:]))
    t0 = time.time()
    with journal.open("w", encoding="utf-8") as out, errlog.open("w", encoding="utf-8") as err:
        proc = subprocess.run(cmd, stdout=out, stderr=err, text=True, encoding="utf-8",
                              errors="replace")
    dur = time.time() - t0
    srv = TMP / "dialog-llama.log"
    if srv.is_file():
        keep = TMP / f"{tag}-server.log"
        shutil.copy2(srv, keep)
        print(f"  серверный лог сохранён: {keep}")
    rows = []
    for line in journal.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    print(f"  rc={proc.returncode} за {dur:.1f} с, строк замера в журнале: {len(rows)}")
    pp1 = None
    for r in rows:
        miss = [k for k in CARRIER_FIELDS if k not in r]
        if r.get("turn") == 1:
            pp1 = r.get("pp")
        print(f"   ход {r.get('turn')}: sha={r.get('sha')} prompt_n={r.get('prompt_n')} "
              f"cached_n={r.get('cached_n')} pp={r.get('pp')} tg={r.get('tg')} "
              f"ram_free_gib={r.get('ram_free_gib')} полей носителя пропущено={len(miss)}"
              + (f" {miss}" if miss else ""))
    if proc.returncode != 0 or not rows:
        tail = errlog.read_text(encoding="utf-8", errors="replace").splitlines()[-8:]
        print("  хвост stderr: " + " | ".join(tail))
        if srv.is_file():
            log = srv.read_text(encoding="utf-8", errors="replace").splitlines()[-12:]
            print("  хвост серверного лога: " + " | ".join(log))
    if pp1 is None:
        print("  ПРОВЕРКА НЕ СОСТОЯЛАСЬ: pp хода 1 не снят - легальность не доказана")
    elif pp1 < PP_LEGAL_MIN:
        print(f"  НЕВАЛИДЕН: измеренный pp хода 1 = {pp1:.1f} ниже границы легальности "
              f"{PP_LEGAL_MIN} - прогон измерял нехватку VRAM, а не механику")
    else:
        print(f"  легален: pp хода 1 = {pp1:.1f} >= {PP_LEGAL_MIN}")
    return {"tag": tag, "rc": proc.returncode, "seconds": round(dur, 1), "pp1": pp1,
            "journal": str(journal), "rows": rows}


def report(runs: list[dict]) -> None:
    rc, out = sh([sys.executable, "-X", "utf8", str(SERIES),
                  *[r["journal"] for r in runs], "--need-carrier"])
    print("\n== series_report.py --need-carrier ==")
    print(f"rc={rc}")
    for line in out.splitlines()[-30:]:
        print("  " + line)
    print("\n== сводка пары ==")
    r1, r2 = runs[0]["rows"], runs[1]["rows"]
    for turn in range(1, TURNS + 1):
        x = next((r for r in r1 if r.get("turn") == turn), None)
        y = next((r for r in r2 if r.get("turn") == turn), None)
        if not x or not y:
            print(f"  ход {turn}: одна из сторон не снята - дельта не выносится")
            continue
        bits = "совпали" if x.get("sha") == y.get("sha") else "РАЗЛИЧАЮТСЯ"
        print(f"  ход {turn}: sha {x.get('sha')} против {y.get('sha')} - биты {bits}; "
              f"prompt_n {x.get('prompt_n')} против {y.get('prompt_n')}")
        for field in ("pp", "tg"):
            p1, p2 = x.get(field) or 0, y.get(field) or 0
            d = (p2 - p1) / p1 * 100 if p1 else 0.0
            print(f"  ход {turn} {field}: прогон1={p1:.4f} прогон2={p2:.4f} дельта {d:+.2f} %")
        print(f"  ход {turn}: ram_free_gib {x.get('ram_free_gib')} против {y.get('ram_free_gib')}, "
              f"engine={x.get('engine_commit')} llama={x.get('llama_commit')}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--preflight", action="store_true", help="только врата (по умолчанию так)")
    ap.add_argument("--run", action="store_true",
                    help="врата, два прогона (1 - холодный, 2 - тёплый) и сводка")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--ncmoe", type=int, default=NCMOE_DEFAULT)
    ap.add_argument("--ctx", type=int, default=CTX)
    ap.add_argument("--ub", type=int, default=UB)
    ap.add_argument("--bin", default=str(EXE_LIVE), help="носитель сборки llama-server.exe")
    ap.add_argument("--no-evict", action="store_true",
                    help="не вытеснять page cache: оба прогона тёплые")
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--tag-base", default="ssd-cw")
    a = ap.parse_args()
    exe = pathlib.Path(a.bin)
    rc = preflight(a.model, a.port, exe)
    if rc:
        print(f"\nврата не пройдены (rc={rc}) - прогонов не было")
        return rc
    if not a.run:
        print("\nрежим --run не запрошен: прогонов не было")
        return 0
    print("\n== состояние кэша перед прогоном 1 ==")
    if a.no_evict:
        print("  вытеснение пропущено по --no-evict: пара будет тёплый/тёплый")
    else:
        print("  вытеснение чтением другого gguf тома: "
              + json.dumps(evict_cache(a.model), ensure_ascii=False))
    print("  probe хвоста модели до прогона 1: "
          + json.dumps(read_probe(a.model), ensure_ascii=False))
    runs = []
    for i in (1, 2):
        runs.append(run_once(a.model, f"{a.tag_base}-{i}", a.ncmoe, a.port, exe, a.ctx, a.ub))
        if runs[-1]["rc"] != 0:
            return 5
        if runs[-1]["pp1"] is not None and runs[-1]["pp1"] < PP_LEGAL_MIN:
            print(f"\nИТОГ: прогон {runs[-1]['tag']} невалиден по измеренному pp "
                  f"(< {PP_LEGAL_MIN}) - пара не снимается")
            return 6
        if i == 1:
            print("\n== состояние кэша перед прогоном 2 (без вытеснения) ==")
            print("  probe хвоста модели после прогона 1: "
                  + json.dumps(read_probe(a.model), ensure_ascii=False))
    report(runs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
