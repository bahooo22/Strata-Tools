"""Как на самом деле зовётся FA-ядро и подключено ли оно в pr-fa-mma.

    python check_q36_fa_symbols_2026_11_08.py

Зачем. В черновике #5467 мы ссылаемся на предзаполнение через attention-ядро, а прежняя мера
q36-fa-hip-2026-11-08.md дала 0 совпадений по /k_fa_prefill/ - то есть имя было угадано, и ссылаться
на строки движка было нечем. Здесь тянем фактические имена: определения __global__ и объявления
запусков в src/qwen35/q36_fa.cuh и src/qwen35/q36_engine.cu обеих вершин (наша pr-fa-mma и main),
плюс все идентификаторы с подстрокой fa/attention в движке - чтобы понять, есть ли в main путь,
который наша правка ускоряет, и не висит ли наш kernel не вызванным.

Только GET raw.githubusercontent для bahooo22/Strata@pr-fa-mma и Niko1221/Strata@main.
Ничего не отправляет, ничего не собирает, GPU не трогает.
"""
from __future__ import annotations

import datetime as dt
import pathlib
import re
import subprocess
import sys
import time

RAW = "https://raw.githubusercontent.com"
SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
TMP = pathlib.Path(r"E:\tmp")

TARGETS = [
    ("bahooo22/Strata", "pr-fa-mma", ["src/qwen35/q36_fa.cuh", "src/qwen35/q36_engine.cu"]),
    ("Niko1221/Strata", "main", ["src/qwen35/q36_engine.cu"]),
]

# определение ядра: "__global__ void name(" (с possible static/attributes между словами)
KERNEL_DEF = re.compile(r"__global__[\w\s\*]*?\b(\w+)\s*\(")
# запуск ядра: "name<<<grid, block...>>>"
KERNEL_LAUNCH = re.compile(r"\b(\w+)\s*<<<")
# любой идентификатор, в котором угадывается attention/fa
FA_IDENT = re.compile(r"\b\w*(?:fa|FA|attention|Attention|attn|Attn)\w*\b")


def fetch(repo: str, ref: str, path: str) -> str | None:
    url = f"{RAW}/{repo}/{ref}/{path}"
    dst = TMP / f"sym-{repo.replace('/', '_')}-{ref}-{path.replace('/', '_')}"
    last = None
    for wait in (0, 2, 5, 10):
        if wait:
            time.sleep(wait)
        try:
            subprocess.run(["curl", "-fsSL", "--max-time", "120", "-o", str(dst), url], check=True)
            return dst.read_text(encoding="utf-8", errors="replace")
        except subprocess.CalledProcessError as e:
            last = e
    print(f"МЕРКА НЕ СНИТА: {url} -> curl rc {last.returncode if last else '?'}", file=sys.stderr)
    return None


def main() -> int:
    lines = [f"# Имена FA-ядер и их вызовы (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]
    fails = 0
    for repo, ref, paths in TARGETS:
        for p in paths:
            txt = fetch(repo, ref, p)
            if txt is None:
                fails += 1
                continue
            src = txt.splitlines()
            defs = [(i, m.group(1)) for i, ln in enumerate(src, 1) for m in [KERNEL_DEF.search(ln)] if m]
            launches = [(i, m.group(1)) for i, ln in enumerate(src, 1) for m in [KERNEL_LAUNCH.search(ln)] if m]
            lines.append(f"### {repo}@{ref}: {p} - {len(src)} строк")
            lines.append("")
            lines.append(f"- определений __global__: {len(defs)}")
            for i, n in defs[:20]:
                lines.append(f"  - {n} @ {i}: {src[i-1].strip()[:140]}")
            lines.append(f"- запусков <<<>>>: {len(launches)}")
            for i, n in launches[:20]:
                lines.append(f"  - {n} @ {i}: {src[i-1].strip()[:140]}")
            # имена с fa/attn, которых нет среди запусков - кандидаты на «определено, но не вызвано»
            launched = {n for _, n in launches}
            fa_lines = []
            for i, ln in enumerate(src, 1):
                if "#include" in ln and ("q36_fa" in ln or "fa" in ln.split("/")[-1]):
                    fa_lines.append((i, ln.strip()[:140]))
            lines.append(f"- #include fa-заголовков: {len(fa_lines)}")
            for i, t in fa_lines[:10]:
                lines.append(f"  - @ {i}: {t}")
            defined_names = {n for _, n in defs}
            orphan = sorted(defined_names - launched)
            lines.append(f"- ядер определено и НЕ запущено в этом же файле: {orphan}")
            lines.append("")

    # сводка: есть ли вообще слово fa_prefill / flash в движке
    for repo, ref in (("bahooo22/Strata", "pr-fa-mma"), ("Niko1221/Strata", "main")):
        txt = fetch(repo, ref, "src/qwen35/q36_engine.cu")
        if txt is None:
            fails += 1
            continue
        src = txt.splitlines()
        for pat in (r"flash", r"\bFA\b", r"fa_", r"_fa", r"q36_fa", r"mma"):
            found = [i for i, ln in enumerate(src, 1) if re.search(pat, ln)]
            lines.append(f"- {repo}@{ref}: /{pat}/ {len(found)}" + (f", строки {found[:12]}" if found else ""))
        lines.append("")

    dig = "\n".join(lines) + "\n"
    dst = SESS / f"q36-fa-symbols-{dt.date.today():%Y-%m-%d}.md"
    dst.write_text(dig, encoding="utf-8")
    print(f"дайджест: {dst} строк {dig.count(chr(10))} байт {len(dig.encode('utf-8'))} провалов {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
