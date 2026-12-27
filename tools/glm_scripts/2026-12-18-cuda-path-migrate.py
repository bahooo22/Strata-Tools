"""Миграция ссылок на удаляемый F:\\CUDA\\cuda-13.3 -> установленный CUDA в Program Files.

Запуск: python 2026-12-18-cuda-path-migrate.py [--apply]
Без --apply только показывает, что было бы изменено.
"""
import pathlib
import sys

ROOT = pathlib.Path(r"C:\Projects\Strata-3060Ti")
APPLY = "--apply" in sys.argv

NW = r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3"   # windows-разделители
NF = "C:/Program Files/NVIDIA GPU Computing Toolkit/CUDA/v13.3"     # forward-разделители


def B(s: str) -> bytes:
    return s.encode("utf-8")


def replace_in(path: pathlib.Path, pairs, must=True):
    data = path.read_bytes()
    orig = data
    total = 0
    for old, new in pairs:
        ob, nb = B(old), B(new)
        n = data.count(ob)
        if n == 0 and must:
            raise SystemExit(f"НЕ НАЙДЕНО в {path}: {old!r}")
        if n:
            data = data.replace(ob, nb)
            total += n
    if data != orig:
        if APPLY:
            path.write_bytes(data)
        print(f"{'OK ' if APPLY else 'DRY'} {total:2d}  {path.relative_to(ROOT)}")
    return total


# ---------- 1. Все .bat/.ps1 в harness/scripts (кроме build_kit.ps1/pack_kit.ps1 — они ниже) ----------
def generic_bat(path: pathlib.Path):
    return replace_in(path, [
        ('set "CUDA_DIR=F:\\CUDA\\cuda-13.3"', f'set "CUDA_DIR={NW}"'),
        ('set PATH=F:\\CUDA\\cuda-13.3\\bin;%PATH%',
         f'set "PATH={NW}\\bin\\x64;{NW}\\bin;%PATH%"'),
        ('%CUDA_DIR%\\bin;', '%CUDA_DIR%\\bin\\x64;%CUDA_DIR%\\bin;'),
    ], must=False)


def generic_runtime_py(path: pathlib.Path):
    return replace_in(path, [
        ('F:\\CUDA\\cuda-13.3\\bin', f'{NW}\\bin\\x64'),
        ('F:/CUDA/cuda-13.3/bin', f'{NF}/bin/x64'),
    ], must=False)


changed = 0
for p in sorted((ROOT / "harness" / "scripts").iterdir()):
    if not p.is_file():
        continue
    if p.suffix.lower() == ".bat":
        changed += generic_bat(p)
    elif p.name == "bench_q36.ps1":
        changed += replace_in(p, [
            ('$cuda = "F:\\CUDA\\cuda-13.3\\bin"', f'$cuda = "{NW}\\bin\\x64"'),
        ])

# ---------- 2. Custom: build_kit.ps1 ----------
bk = ROOT / "harness" / "scripts" / "build_kit.ps1"
changed += replace_in(bk, [
    ('[string]$Cuda = "F:\\CUDA\\cuda-13.3",', f'[string]$Cuda = "{NW}",'),
    ("$env:PATH = \"$venvBin;$(Join2 $Cuda 'bin');\" + $env:PATH",
     "$env:PATH = \"$venvBin;$(Join2 $Cuda 'bin\\x64');$(Join2 $Cuda 'bin');\" + $env:PATH"),
    (
        "# cuobjdump нужен, чтобы доказать архитектуры фактом, а не обещанием. В наборе CUDA на F: его\n"
        "# может не быть (у стенда F:\\CUDA\\cuda-13.3 даёт nvcc.exe, а cuobjdump.exe лежит только в\n"
        "# \"C:\\Program Files\\NVIDIA GPU Computing Toolkit\\CUDA\\v13.3\\bin\"), и прежняя строка\n"
        "# `$cuobj = Join2 $Cuda \"bin\\cuobjdump.exe\"` без проверки молча отдавала несуществующий путь:\n",
        "# cuobjdump нужен, чтобы доказать архитектуры фактом, а не обещанием. В некоторых наборах CUDA\n"
        "# рядом с nvcc.exe его может не быть, и прежняя строка\n"
        "# `$cuobj = Join2 $Cuda \"bin\\cuobjdump.exe\"` без проверки молча отдавала несуществующий путь:\n",
    ),
    ('foreach ($base in @("F:\\CUDA", "C:\\Program Files\\NVIDIA GPU Computing Toolkit\\CUDA")) {',
     'foreach ($base in @("C:\\Program Files\\NVIDIA GPU Computing Toolkit\\CUDA")) {'),
])

# ---------- 3. Custom: pack_kit.ps1 ----------
pk = ROOT / "harness" / "scripts" / "pack_kit.ps1"
changed += replace_in(pk, [
    (
        '        $CudaBin = (Read-JsonNoBom $bmPath "build-measure").cuda\n'
        '        if ($CudaBin) { $CudaBin = Join2 $CudaBin "bin" }\n',
        '        $CudaBin = (Read-JsonNoBom $bmPath "build-measure").cuda\n'
        '        if ($CudaBin) { $CudaBin = Join2 $CudaBin "bin" }\n'
        '        # В официальной установке CUDA 13.3 на Windows runtime-DLL лежат в bin\\x64, а не в bin.\n'
        '        if ($CudaBin -and -not (Test-Path -LiteralPath (Join2 $CudaBin "cublas64_13.dll")) -and\n'
        '            (Test-Path -LiteralPath (Join2 $CudaBin "x64\\cublas64_13.dll"))) {\n'
        '            $CudaBin = Join2 $CudaBin "x64"\n'
        '        }\n',
    ),
])

# ---------- 4. Custom: kit_arch_probe.py (фикстура round-trip) ----------
kap = ROOT / "harness" / "scripts" / "kit_arch_probe.py"
changed += replace_in(kap, [
    ("r'F:\\CUDA\\cuda-13.3\\bin\\nvcc.exe'", f"r'{NW}\\bin\\nvcc.exe'"),
])

# ---------- 5. Харнесс README (строка окружения стенда) ----------
for name in ("README.md", "README_en.md"):
    rd = ROOT / "harness" / name
    changed += replace_in(rd, [
        ("`F:\\CUDA\\cuda-13.3`", f"`{NW}`"),
    ])

# ---------- 6. Рантайм-Python и research-скрипты ----------
py_files = [
    ROOT / "harness" / "gateway" / "launcher.py",
    ROOT / "engine" / "terminal" / "fork_setup.py",
    ROOT / "engine" / "terminal" / "tools" / "image" / "animate.py",
    ROOT / "engine" / "terminal" / "tools" / "image" / "sakura.py",
    ROOT / "engine" / "docs" / "tools" / "ctx_bench.py",
    ROOT / "tools" / "ctx_bench.py",
]
research = ROOT / "docs" / "scripts" / "research"
for p in sorted(research.iterdir()):
    if p.is_file() and p.suffix.lower() in (".py",):
        py_files.append(p)
    if p.is_file() and p.suffix.lower() == ".bat":
        if p.name == "build_llama_trace.bat":
            changed += replace_in(p, [
                (
                    "  -DCMAKE_CUDA_COMPILER=F:/CUDA/cuda-13.3/bin/nvcc.exe ^",
                    f'  "-DCMAKE_CUDA_COMPILER={NF}/bin/nvcc.exe" ^',
                ),
            ])
        else:
            changed += generic_bat(p)
    if p.is_file() and p.suffix.lower() == ".ps1":
        changed += replace_in(p, [
            ('F:\\CUDA\\cuda-13.3\\bin', f'{NW}\\bin\\x64'),
            ('F:/CUDA/cuda-13.3/bin', f'{NF}/bin/x64'),
        ], must=False)
for p in py_files:
    changed += generic_runtime_py(p)

print(f"итого замен: {changed}; режим: {'APPLY' if APPLY else 'DRY'}")
