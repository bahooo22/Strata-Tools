"""Два мелких контроля для отчёта по локальному ПК.

  --recover  файлы рабочего каталога сеанса, у которых в имени вместо `E:\\tmp\\`
             оказался символ U+F03A (след PowerShell-подстановки): сохранить
             содержимое в хранилище glm под нормальным именем. Исходники не трогаем.
  --counts   сколько артефактов и байт лежит в glm-хранилище с 2026-11-14 16:30
             (по сеансовым каталогам и scripts), чтобы в отчёте стоять цифрой, а не «много».
"""

import datetime as dt
import pathlib
import sys

WORKDIR = pathlib.Path(r"E:\eXample\Documents\Source\Github\Fork\gpu-unlock")
GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
OUT_DIR = GLM / "2026-11-16_session"
SINCE = dt.datetime(2026, 11, 14, 16, 30)
BAD = chr(0xF03A)

SLUGS = {
    "acc_llama": "ci-acceptance-llama-2026-11-13.txt",
    "acc_strata": "ci-acceptance-strata-2026-11-13.txt",
    "meas_strata": "ci-measures-strata-2026-11-13.txt",
}


def mode_recover() -> int:
    print("=== --recover ===")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    hits = [p for p in WORKDIR.iterdir() if p.is_file() and BAD in p.name]
    if not hits:
        print("  файлов с U+F03A в имени нет")
        return 0
    for p in sorted(hits):
        tag = next((k for k in SLUGS if k in p.name), None)
        if tag is None:
            print(f"  {p.name!r}: не опознан, пропускаю")
            continue
        body = p.read_text(encoding="utf-8", errors="replace")
        dst = OUT_DIR / SLUGS[tag]
        header = (f"# Восстановлено 16.11 из файла рабочего каталога с испорченным именем\n"
                  f"# имя исходника (repr): {p.name!r}\n"
                  f"# вес исходника: {p.stat().st_size:,} Б, mtime "
                  f"{dt.datetime.fromtimestamp(p.stat().st_mtime):%Y-%m-%d %H:%M:%S}\n\n")
        dst.write_text(header + body, encoding="utf-8")
        print(f"  сохранено: {dst.name}  ({len(body)} симв.)  из {p.name!r}")
    return 0


def mode_counts() -> int:
    print("=== --counts: артефакты glm с 2026-11-14 16:30 ===")
    total_n = total_b = 0
    for sub in sorted(GLM.iterdir()):
        if not sub.is_dir():
            continue
        n = b = 0
        for p in sub.rglob("*"):
            if not p.is_file():
                continue
            if dt.datetime.fromtimestamp(p.stat().st_mtime) >= SINCE:
                n += 1
                b += p.stat().st_size
        if n:
            print(f"  {sub.name}: файлов {n}, {b:,} Б ({b / 2**20:,.1f} МиБ)")
            total_n += n
            total_b += b
    print(f"  ИТОГО: {total_n} файлов, {total_b:,} Б ({total_b / 2**20:,.1f} МиБ)")
    return 0


def main() -> int:
    modes = {"--recover": mode_recover, "--counts": mode_counts}
    for a in [x for x in sys.argv[1:] if x.startswith("--")] or ["--counts"]:
        fn = modes.get(a)
        if fn is None:
            print(f"неизвестный режим: {a}")
            return 2
        rc = fn()
        if rc:
            return rc
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
