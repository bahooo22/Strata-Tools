"""Правдивы ли ссылки-якоря внутри q36_fa.cuh и его черновика PR.

    python check_pr_anchor_truth_2026_11_08.py

Зачем. В шапке src/q36_fa.cuh (строки 1-42) намеренно много ссылок на строки другого файла:
"Replaces the cuBLAS branch of q36_engine.cu:2275-2302", "q36_engine.cu:1657", "k_to_f16 :2273",
"k16/v16 :1655-1656", "k_kv_f16_kv :2256-2270", "att :1639", "k_gate_mul :2303", плюс
"qsa_prompt_attn.cu:91-95", "qsa_prompt_attn.cu:57-72", "CMakeLists.txt:917", "ggml-cuda/mma.cuh (1606
lines)" и "prep2/fa-pilot-design.md section 1". Мера q36-fa-wiring сняла cuBLAS-ветку того же движка
на строках 1984-2013, а не 2275-2302: то есть часть якорей уже устарела, и ревьюер, открывший файл
по ссылке, попадёт в другое место. Отдельно шапка утверждает "NOT IN ANY BUILD TARGET ON PURPOSE:
no engine file includes it yet", тогда как q36_engine.cu:31 его включает и 1359-1363 читают env -
прямое противоречие в комментарии внутри PR.

Что меряем (только GET, без сборки):
  1. все ссылки вида файл:строки из q36_fa.cuh - существует ли файл в pr-fa-mma и попадает ли номер
     в фактическое число строк целевого файла;
  2. есть ли в движке символы, на которые ссылается шапка (k_kv_f16_kv, k_gate_mul, k_to_f16, q16/k16/v16);
  3. число строк mma.cuh в upstream llama.cpp - против заявленных 1606;
  4. существует ли prep2/fa-pilot-design.md где-нибудь в репозитории.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import re
import subprocess
import sys
import time
import urllib.request

RAW = "https://raw.githubusercontent.com"
API = "https://api.github.com"
SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
TMP = pathlib.Path(r"E:\tmp")
UA = {"User-Agent": "strata-pr-review"}

REF = "bahooo22/Strata/pr-fa-mma/src/qwen35/"


def get(url: str, dst: pathlib.Path) -> str | None:
    last = None
    for wait in (0, 2, 5, 10):
        if wait:
            time.sleep(wait)
        try:
            subprocess.run(["curl", "-fsSL", "--max-time", "120", "-H", f"User-Agent: strata-pr-review",
                             "-o", str(dst), url], check=True)
            return dst.read_text(encoding="utf-8", errors="replace")
        except subprocess.CalledProcessError as e:
            last = e
    print(f"МЕРКА НЕ СНИТА: {url} -> curl rc {last.returncode if last else '?'}", file=sys.stderr)
    return None


def main() -> int:
    lines = [f"# Правда ссылок-якорей в PR-диффе (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]
    fails = 0

    hdr_t = get(f"{RAW}/{REF}q36_fa.cuh", TMP / "at-q36_fa.cuh")
    eng_t = get(f"{RAW}/{REF}q36_engine.cu", TMP / "at-q36_engine.cu")
    cmk_t = get("https://raw.githubusercontent.com/bahooo22/Strata/pr-fa-mma/CMakeLists.txt", TMP / "at-CMakeLists.txt")
    if not (hdr_t and eng_t):
        return 2

    hs, es = hdr_t.splitlines(), eng_t.splitlines()
    elines = len(es)

    # 1. ссылки вида файл:число из шапки (первые 60 строк - там договорённости)
    link_re = re.compile(r"([\w./-]+\.(?:cu|cuh|cpp|hpp|md|txt)):(\d+)(?:\s*-\s*(\d+))?")
    found = []
    for i, ln in enumerate(hs[:60], 1):
        for m in link_re.finditer(ln):
            found.append((i, m.group(1), int(m.group(2)), int(m.group(3) or 0)))
    lines.append(f"- ссылок вида файл:строки в шапке q36_fa.cuh: {len(found)}")
    for i, f, a, b in found:
        n = elines if f.endswith("q36_engine.cu") else None
        tail = ""
        if n is not None:
            inside = 1 <= a <= n
            out = 1 <= b <= n if b else True
            tail = f" (движок {n} строк, в диапазоне: {inside and out})"
        lines.append(f"  - шапка :{i} -> {f}:{a}" + (f"-{b}" if b else "") + tail)
    lines.append("")

    # где реально лежит cuBLAS-ветка attention в этом же файле
    def lines_with(pat):
        return [i for i, ln in enumerate(es, 1) if re.search(pat, ln)]
    cu = lines_with(r"scores GEMM failed|attention values GEMM failed|k_attn_softmax16<<<")
    lines.append(f"- фактические строки cuBLAS-ветки attention в движке: {cu}")
    for name in ("k_kv_f16_kv", "k_kv_f16", "k_gate_mul", "k_to_f16", "q16", "k16", "v16", "att_s", "att_p16"):
        hits = lines_with(rf"\b{name}\b")
        lines.append(f"  - /{name}/ в движке: {len(hits)}" + (f", первые {hits[:8]}" if hits else ""))
    lines.append("")

    # 2. противоречие "NOT IN ANY BUILD TARGET"
    inc = lines_with(r'#include\s+"q36_fa\.cuh"')
    envs = lines_with(r"STRATA_Q36_FA")
    lines.append(f"- движок включает q36_fa.cuh: строки {inc}; STRATA_Q36_FA* в движке: строки {envs}")
    lines.append(f"- шапка q36_fa.cuh :41-42 утверждает, что файл не входит ни в одну цель сборки "
                 f"и его никто не включает -> противоречие: {'НЕТ' if inc else 'нет'}\n")

    # 3. CMakeLists.txt:917 - что там на самом деле
    if cmk_t:
        cs = cmk_t.splitlines()
        lines.append(f"- CMakeLists.txt pr-fa-mma строк {len(cs)}; строка 917: "
                     f"{cs[916].strip()[:120] if len(cs) >= 917 else 'нет такой строки'}")
        inc917 = [i for i, ln in enumerate(cs, 1) if re.search(r"qwen35|target_include_directories|strata_qwen35", ln)]
        lines.append(f"- строки CMakeLists с qwen35/include-директориями: {inc917[:20]} (всего {len(inc917)})\n")
    else:
        fails += 1

    # 4. mma.cuh upstream - против "1606 lines"
    mma = get("https://raw.githubusercontent.com/ggml-org/llama.cpp/master/ggml/src/ggml-cuda/mma.cuh",
              TMP / "at-mma.cuh")
    if mma:
        lines.append(f"- upstream ggml-cuda/mma.cuh сейчас {len(mma.splitlines())} строк (заявлено 1606)")
    else:
        fails += 1

    # 5. есть ли qsa_prompt_attn.cu и prep2/fa-pilot-design.md в репо
    for path in ("src/qwen35/qsa_prompt_attn.cu", "prep2/fa-pilot-design.md", "docs/research/fa-attention.md"):
        url = f"{API}/repos/bahooo22/Strata/contents/{path}?ref=pr-fa-mma"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                d = json.load(r)
                lines.append(f"- {path}: ЕСТЬ, {d.get('size')} байт")
        except Exception as e:
            lines.append(f"- {path}: нет ({type(e).__name__} {getattr(e, 'code', '')})")
    lines.append("")

    dig = "\n".join(lines) + "\n"
    dst = SESS / f"pr-anchor-truth-{dt.date.today():%Y-%m-%d}.md"
    dst.write_text(dig, encoding="utf-8")
    print(f"дайджест: {dst} строк {dig.count(chr(10))} байт {len(dig.encode('utf-8'))} провалов {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
