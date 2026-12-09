#!/usr/bin/env python -X utf8
# Холодность стендовых прогонов по ninja-логам: максимальный счётчик [N/M] (план
# вызова), число выполненных рёбер и разбивка по типам шагов. Мера показывает,
# какой из build_s годится в обоснование timeout-minutes.
import glob, os, re

R = r"C:/Projects/Strata-3060Ti/dist"
EDGE = re.compile(r"\[(\d+)/(\d+)\]")
BUILD = re.compile(r"Building (?:CUDA|C|CXX) object")
LINK = re.compile(r"Linking (?:C|CXX|CUDA) (?:executable|shared library)")
ARCH = re.compile(r"compute_([0-9]+[a-z]?)")

for log in sorted(glob.glob(f"{R}/*/build*.log")):
    done, plan, builds, links, archs = set(), set(), 0, 0, set()
    with open(log, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            m = EDGE.search(line)
            if m:
                plan.add(int(m.group(2)))
                if "]: " in line or True:
                    done.add(int(m.group(1)))
            if BUILD.search(line):
                builds += 1
            if LINK.search(line):
                links += 1
            archs.update(ARCH.findall(line))
    tag = log.replace(R + "\\", "").replace("\\", "/")
    plans = ", ".join(str(x) for x in sorted(plan))
    print(f"{tag:52} выполнено рёбер={len(done):4}  план={{N/M}}: {plans}")
    print(f"{'':52} компиляций={builds:5} линковок={links:3}  archs в логе={sorted(archs)}")
