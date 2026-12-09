"""Мерка цены одного инстанса down-ядра: размеры секций .text из fatbin уже собранного iq_kernels.cu.obj.

cuobjdump --dump-elf печатает таблицу секций каждого embedded cubin; для каждой
секции .text.<mangled> берём размер и группируем по целому аргументу шаблона (ILiNN E).
Ничего не собираем и не запускаем на GPU - только офлайн-разбор файла сборки.
"""
from __future__ import annotations

import collections
import pathlib
import re
import subprocess
import sys

CUOBJDUMP = r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3\bin\cuobjdump.exe"
ENGINE = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti\engine")

# строка таблицы секций: индекс, offset, size, flags ... [PROGBITS] ... имя
SEC_RE = re.compile(r"^\s*(\d+)\s+([0-9a-f]+)\s+([0-9a-f]+)\s+([0-9a-f]+)\s+([0-9a-f]+)\s+([0-9a-f]+)", re.I)
IL_RE = re.compile(r"ILi(\d+)E")


def dump_lines(obj: pathlib.Path) -> list[str]:
    proc = subprocess.run([CUOBJDUMP, "--dump-elf", str(obj)], capture_output=True, text=True,
                          errors="replace", timeout=900)
    if proc.returncode != 0:
        sys.exit(f"cuobjdump rc={proc.returncode}: {proc.stderr[:400]}")
    return proc.stdout.splitlines()


def sections(lines: list[str]) -> list[tuple[str, int]]:
    rows = []
    for line in lines:
        i = line.find(".text.")
        if i == -1:
            continue
        cols = line[:i].split()   # индекс (hex), смещение, размер, flags, ... - до имени секции
        if len(cols) < 3:
            continue
        name = line[i + len(".text."):].split()[0]
        try:
            size = int(cols[2], 16)
        except ValueError:
            continue
        if size:
            rows.append((name, size))
    return rows


def raw_mode(obj: pathlib.Path, patterns: list[str]) -> int:
    lines = dump_lines(obj)
    for pat in patterns:
        hits = [ln for ln in lines if pat in ln and ("text." in ln or "symtab" in ln.lower())]
        print(f"\n{pat!r}: строк {len(hits)}")
        for ln in hits[:8]:
            print("  " + ln[:220])
    return 0


def grep_mode(obj: pathlib.Path, patterns: list[str]) -> int:
    lines = dump_lines(obj)
    print(f"файл: {obj.name}, строк вывода: {len(lines)}")
    rows = sections(lines)
    for pat in patterns:
        hits = [(n, s) for n, s in rows if pat in n]
        print(f"\nшаблон {pat!r}: секций {len(hits)}, сумма {sum(s for _, s in hits)} Б")
        for n, s in sorted(hits, key=lambda r: -r[1])[:6]:
            print(f"  {s:>9} Б   {n[:110]}")
    return 0


def sample(obj: pathlib.Path) -> int:
    lines = dump_lines(obj)
    hits = [ln for ln in lines if "text" in ln.lower()][:12]
    print(f"всего строк вывода: {len(lines)}")
    for ln in hits:
        print(repr(ln[:200]))
    return 0


def main() -> int:
    obj = ENGINE / "build" / "CMakeFiles" / "strata_kernels.dir" / "src" / "kernels" / "cuda" / "iq_kernels.cu.obj"
    if not obj.exists():
        sys.exit(f"нет файла {obj}")
    if "--sample" in sys.argv:
        return sample(obj)
    if "--grep" in sys.argv:
        return grep_mode(obj, sys.argv[sys.argv.index("--grep") + 1:])
    if "--raw" in sys.argv:
        return raw_mode(obj, sys.argv[sys.argv.index("--raw") + 1:])
    lines = dump_lines(obj)
    rows = sections(lines)
    print(f"файл: {obj}")
    print(f"размер obj: {obj.stat().st_size} Б, строк вывода cuobjdump: {len(lines)}, "
          f"секций .text с ненулевым размером: {len(rows)}")
    total = sum(s for _, s in rows)
    print(f"сумма .text: {total} Б")

    # только down-ядра: имя секции содержит down
    down = [(n, s) for n, s in rows if "down" in n.lower()]
    print(f"\ndown-секций: {len(down)}, сумма {sum(s for _, s in down)} Б")
    fam = collections.defaultdict(lambda: collections.defaultdict(int))
    for name, size in down:
        m = IL_RE.search(name)
        key = "no-type-arg" if not m else m.group(1)
        base = name.split("ILi")[0]
        fam[base][key] += size
    for base in sorted(fam, key=lambda b: -sum(fam[b].values())):
        per = fam[base]
        med = sorted(per.values())[len(per) // 2] if per else 0
        print(f"  {base[:72]:<72} инстансов {len(per):>3}  сумма {sum(per.values()):>10} Б  медиана {med:>9} Б")
        if len(per) <= 40:
            print("      " + "  ".join(f"t{t}={v}" for t, v in sorted(per.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0)))
    print("\nполный список down-секций (размер, тип из аргумента шаблона, имя):")
    for n, s in sorted(down, key=lambda r: -r[1]):
        m = IL_RE.search(n)
        print(f"  {s:>9} Б  t={(m.group(1) if m else '?'):<4} {n[:110]}")
    print("\nвсе семьи секций с целым аргументом шаблона (для проверки, где ещё лежат down-ряды):")
    fams = collections.defaultdict(lambda: collections.defaultdict(int))
    for n, s in rows:
        m = IL_RE.search(n)
        if not m:
            continue
        base = n[:n.index("ILi")]
        fams[base][m.group(1)] += s
    for base in sorted(fams, key=lambda b: -sum(fams[b].values()))[:12]:
        short = base[base.index("native"):] if "native" in base else base[-40:]
        per = fams[base]
        print(f"  {short:<34} n={len(per):>2} сумма {sum(per.values()):>9} Б  типы: " +
              " ".join(f"{t}" for t in sorted(per, key=lambda x: -per[x])))
    print("\nпримеры имён первых down-секций:")
    for n, s in down[:10]:
        print(f"  {s:>9} Б  {n[:120]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
