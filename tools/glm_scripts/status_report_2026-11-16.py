"""Статус-мерка для отчёта по работе с локальным стендом (RTX 3060 Ti).

Режимы (можно несколько за один прогон):
  --pack        состояние перепаковок на F: (фактические байты против ожидаемых) + хвосты логов
  --disks       свободное место C/D/E/F/G
  --inventory   артефакты glm за 14-16.11 и scripts с mtime в окне
  --sessions    список JSONL-логов сеансов с размерами

Только чтение. Ничего не пишет.
"""

import datetime as dt
import pathlib
import shutil
import sys

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
PACK_DIR = pathlib.Path(r"F:\Strata\models")
LOG_DIR = GLM / "2026-11-15_session"

# Ожидаемые размеры результатов перепаковки в f32 (сняты 15.11 из мерки годности).
EXPECTED = {
    "KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-Q5_K_M-ssm-f32.gguf": 25_360_558_784,
    "huihui-qwen3.6-35b-a3b-claude-4.7-opus-abliterated-q5_k_m-ssm-f32.gguf": 24_742_157_152,
}

LOG_TAILS = [
    "repack-kat-q5km-f32-2026-11-15.log",
    "repack-huihui-q5km-f32-2026-11-15.log",
]

SESSION_DAYS = ["2026-11-14_session", "2026-11-15_session", "2026-11-16_session"]
WINDOW_START = dt.datetime(2026, 11, 14, 16, 0)


def gib(n: float) -> str:
    return f"{n / 2**30:,.2f} ГиБ"


def ts(p: pathlib.Path) -> str:
    return dt.datetime.fromtimestamp(p.stat().st_mtime).strftime("%m-%d %H:%M:%S")


def mode_pack() -> None:
    print("=== --pack: F:\\Strata\\models ===")
    if not PACK_DIR.exists():
        print("каталог не существует")
    else:
        total = 0
        for p in sorted(PACK_DIR.iterdir()):
            if not p.is_file():
                print(f"  <dir> {p.name}")
                continue
            size = p.stat().st_size
            total += size
            exp = EXPECTED.get(p.name)
            verdict = ""
            if exp is not None:
                if size == exp:
                    verdict = "  ГОТОВО (байт в байт)"
                elif size > exp:
                    verdict = f"  ПРЕВЫШЕНИЕ +{size - exp:,} Б"
                else:
                    verdict = f"  НЕ ЗАВЕРШЕНО: не хватает {exp - size:,} Б ({size / exp * 100:.1f} %)"
            print(f"  {size:>16,} Б  {ts(p)}  {p.name}{verdict}")
        print(f"  итого файлов в каталоге: {gib(total)}")
        print(f"  свободно на томе F: {gib(shutil.disk_usage('F:/').free)}")
    print("\n=== --pack: хвосты логов репаковки ===")
    for name in LOG_TAILS:
        p = LOG_DIR / name
        print(f"\n--- {name} ---")
        if not p.exists():
            print("  лог не найден")
            continue
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        print(f"  строк={len(lines)}  размер={p.stat().st_size:,} Б  mtime={ts(p)}")
        for ln in lines[-12:]:
            print("  | " + ln)


def mode_disks() -> None:
    print("=== --disks ===")
    for d in ["C:\\", "D:\\", "E:\\", "F:\\", "G:\\"]:
        try:
            used = shutil.disk_usage(d)
            print(f"  {d} свободно {gib(used.free)} из {gib(used.total)}")
        except OSError as exc:
            print(f"  {d} недоступно: {exc}")


def mode_inventory() -> None:
    print("=== --inventory: артефакты glm ===")
    for day in SESSION_DAYS:
        d = GLM / day
        print(f"\n--- {day} ---")
        if not d.exists():
            print("  каталога нет")
            continue
        rows = []
        for p in sorted(d.rglob("*")):
            if p.is_file():
                rows.append((p.stat().st_mtime, p))
        rows.sort()
        for _, p in rows:
            rel = p.relative_to(d)
            print(f"  {ts(p)}  {p.stat().st_size:>11,} Б  {rel}")
    print("\n--- glm/scripts (mtime >= 2026-11-14 16:00) ---")
    sdir = GLM / "scripts"
    for p in sorted(sdir.glob("*")):
        if not p.is_file():
            continue
        m = dt.datetime.fromtimestamp(p.stat().st_mtime)
        if m >= WINDOW_START:
            print(f"  {m:%m-%d %H:%M:%S}  {p.stat().st_size:>9,} Б  {p.name}")


def mode_sessions() -> None:
    print("=== --sessions: JSONL-логи сеансов ===")
    roots = [
        pathlib.Path(r"C:\Users\eXample\.qoder\projects"),
        pathlib.Path(r"G:\.qoder-data\projects"),
    ]
    for root in roots:
        if not root.exists():
            print(f"\n--- {root} — нет ---")
            continue
        print(f"\n--- {root} ---")
        rows = []
        for p in root.rglob("*.jsonl"):
            m = dt.datetime.fromtimestamp(p.stat().st_mtime)
            if m >= WINDOW_START:
                rows.append((m, p))
        rows.sort()
        for m, p in rows:
            print(f"  {m:%m-%d %H:%M:%S}  {p.stat().st_size / 2**20:>8,.1f} МиБ  {p}")


def mode_models() -> None:
    print("=== --models: носители на трёх томах ===")
    dirs = [r"D:\Strata\models", r"F:\Strata\models", r"G:\Strata+Llama\Models"]
    for d in dirs:
        p = pathlib.Path(d)
        print(f"\n--- {d} ---")
        if not p.exists():
            print("  каталога нет")
            continue
        for sub in sorted(p.rglob("*.gguf")):
            if not sub.is_file():
                continue
            st = sub.stat()
            print(f"  {st.st_size:>16,} Б  {dt.datetime.fromtimestamp(st.st_mtime):%m-%d %H:%M}  {sub}")


def mode_stray() -> None:
    print("=== --stray: посторонние файлы рабочего каталога сеанса ===")
    root = pathlib.Path(r"E:\eXample\Documents\Source\Github\Fork\gpu-unlock")
    for p in sorted(root.iterdir()):
        st = p.stat()
        kind = "каталог" if p.is_dir() else "файл"
        codepts = " ".join(f"U+{ord(ch):04X}" for ch in p.name if ord(ch) > 127)
        print(f"\n  {kind}  {st.st_size:>10,} Б  {dt.datetime.fromtimestamp(st.st_mtime):%m-%d %H:%M}  {p.name!r}")
        if codepts:
            print(f"      не-ASCII символы в имени: {codepts}")
        if p.is_file() and st.st_size < 200_000:
            try:
                head = p.read_text(encoding="utf-8", errors="replace").splitlines()[:6]
            except OSError as exc:
                head = [f"<не читается: {exc}>"]
            for ln in head:
                print(f"      | {ln[:160]}")


def main() -> int:
    args = [a for a in sys.argv[1:] if a.startswith("--")]
    if not args:
        args = ["--pack", "--disks"]
    modes = {
        "--pack": mode_pack,
        "--disks": mode_disks,
        "--inventory": mode_inventory,
        "--sessions": mode_sessions,
        "--models": mode_models,
        "--stray": mode_stray,
    }
    for a in args:
        fn = modes.get(a)
        if fn is None:
            print(f"неизвестный режим: {a}")
            return 2
        fn()
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
