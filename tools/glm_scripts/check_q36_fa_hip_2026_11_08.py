"""Собирается ли src/qwen35/q36_fa.cuh и q36_engine.cu из PR HIP-бортом Strata.

    python check_q36_fa_hip_2026_11_08.py

Зачем. CONTRIBUTING Strata: "Build every backend a code change touches, including CUDA, HIP, and
SYCL where applicable". Мера list_strata_bilingual + чтение CMakeLists main показали, что
strata_qwen35 (src/qwen35/q36_engine.cu) объявлена внутри общего блока
if(STRATA_ENABLE_CUDA OR STRATA_ENABLE_HIP) (CMakeLists.txt main, строка 467) и снята только для
gfx906 (строка 958 if(NOT STRATA_HIP_GFX906)). SYCL (sycl/CMakeLists.txt) и Metal (metal/CMakeLists.txt)
файлы qwen35 не перечисляют ни в одном strata_resolve/add_library. Значит HIP - затронутый бэкенд,
и строка "Not run: HIP, SYCL, Metal" в #5466/#5467/#5468 неточна в обе стороны.

Здесь проверяем по фактическому содержимому ветки pr-fa-mma, выдержит ли его hipcc:
  - PTX-интринсики и asm (mma.sync, ldmatrix, cp.async, wmma) - под HIP их нет;
  - есть ли #ifdef __HIP_PLATFORM_AMD__ / __CUDACC__ / __CUDA_ARCH__ гейты вокруг ядра;
  - как сама ветка уже различает CUDA и HIP в q36_engine.cu (счётчик совпадений и строки-якоря);
  - что делает предикат запуска ядра (sm_80+, H/HKV/HD) - защищён ли он на уровне компиляции.

Только GET репозитория bahooo22/Strata (наши head-ветки) и Niko1221/Strata (main для сравнения).
Ничего не отправляет, ничего не собирает. Сырьё - в E:\\tmp, дайджест - в сеансовый каталог.
"""
from __future__ import annotations

import datetime as dt
import pathlib
import re
import subprocess
import sys

RAW = "https://raw.githubusercontent.com"
SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
TMP = pathlib.Path(r"E:\tmp")

# наши head-ветки и кончик main - из мерки branch-drift-2026-11-08.md
TARGETS = [
    ("bahooo22/Strata", "pr-fa-mma", ["src/qwen35/q36_fa.cuh", "src/qwen35/q36_engine.cu"]),
    ("Niko1221/Strata", "main", ["src/qwen35/q36_engine.cu"]),
]

PORTABILITY = {
    "mma_sync_ptx": r"mma\.sync\.aligned|mma\.m16n8k16|asm volatile.*mma",
    "ldmatrix_ptx": r"ldmatrix\.sync",
    "cp_async_ptx": r"cp\.async\.",
    "wmma_api": r"wmma::|nvcuda::wmma|__nv_wmma",
    "volatile_ptx": r"asm volatile|__syncwarp|__shfl_sync|__ballot_sync",
    "cuda_arch_guard": r"__CUDA_ARCH__|__CUDA_ARCH_LIST__",
    "hip_guard": r"__HIP_PLATFORM_AMD__|__HIPCC__|hip_fp16|hip_runtime",
    "nvcc_guard": r"__CUDACC__|defined\(CUDA\)|STRATA_CUDA_ONLY",
    "fp16_header": r"#include <cuda_fp16.h>|#include <mma.h>|#include <hip/hip_fp16.h>|#include <hip/hip_runtime.h>",
}


def fetch(repo: str, ref: str, path: str) -> str | None:
    url = f"{RAW}/{repo}/{ref}/{path}"
    dst = TMP / f"hip-probe-{repo.replace('/', '_')}-{ref}-{path.replace('/', '_')}"
    last = None
    for wait in (0, 2, 5, 10):
        if wait:
            import time
            time.sleep(wait)
        try:
            subprocess.run(["curl", "-fsSL", "--max-time", "120", "-o", str(dst), url], check=True)
            return dst.read_text(encoding="utf-8", errors="replace")
        except subprocess.CalledProcessError as e:
            last = e
    print(f"МЕРКА НЕ СНИТА: {url} -> curl rc {last.returncode if last else '?'}", file=sys.stderr)
    return None


def report(text: str, label: str, lines: list) -> None:
    hits = {}
    for name, pat in PORTABILITY.items():
        found = [i for i, ln in enumerate(text.splitlines(), 1) if re.search(pat, ln)]
        hits[name] = found
    lines += [f"### {label} - {len(text.splitlines())} строк, {len(text.encode('utf-8'))} байт", ""]
    for name, found in hits.items():
        lines.append(f"- {name}: {len(found)} совпадений" + (f", строки {found[:12]}" if found else ""))
    lines.append("")
    # контекст: первые 4 совпадения по каждому портативному маркеру
    for name in ("mma_sync_ptx", "ldmatrix_ptx", "cp_async_ptx", "wmma_api", "fp16_header", "hip_guard", "cuda_arch_guard"):
        for i in hits[name][:4]:
            ln = text.splitlines()[i - 1].strip()[:160]
            lines.append(f"  {name} @ {i}: {ln}")
    lines.append("")


def main() -> int:
    lines = [f"# Портативность q36 FA под HIP (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]
    fails = 0
    for repo, ref, paths in TARGETS:
        for p in paths:
            txt = fetch(repo, ref, p)
            if txt is None:
                fails += 1
                continue
            report(txt, f"{repo}@{ref}: {p}", lines)

    # отдельно: как в движке уже разведены CUDA и HIP - по числу упоминаний в q36_engine.cu
    for repo, ref in (("bahooo22/Strata", "pr-fa-mma"), ("Niko1221/Strata", "main")):
        txt = fetch(repo, ref, "src/qwen35/q36_engine.cu")
        if txt is None:
            fails += 1
            continue
        for pat in (r"STRATA_HIP", r"__HIP", r"gfx906", r"wave32", r"wave64", r"mma\.m16n8k16", r"k_fa_prefill"):
            found = [i for i, ln in enumerate(txt.splitlines(), 1) if re.search(pat, ln)]
            lines.append(f"- {repo}@{ref}: /{pat}/ совпадений {len(found)}" + (f", строки {found[:10]}" if found else ""))
        lines.append("")

    dig = "\n".join(lines) + "\n"
    dst = SESS / f"q36-fa-hip-{dt.date.today():%Y-%m-%d}.md"
    dst.write_text(dig, encoding="utf-8")
    print(f"дайджест: {dst} строк {dig.count(chr(10))} байт {len(dig.encode('utf-8'))} провалов {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
