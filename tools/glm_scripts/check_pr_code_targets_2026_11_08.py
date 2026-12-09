"""mma16816 в нашем ядре, где живёт qsa_prompt_attn.cu и что реально проверяет тест в llama #31850.

    python check_pr_code_targets_2026_11_08.py

Три вопроса, на которые надо ответить до выпуска правок:

1. q36_fa.cuh:9 ссылается на "qsa_prompt_attn.cu:57-72" как на источник mma16816 "copied verbatim".
   src/qwen35/qsa_prompt_attn.cu - 404 и в pr-fa-mma, и в main, а в bench-файлах символа mma16816 нет
   (мера mma16816-home-2026-11-08.md). Смотрим, есть ли mma16816 в самом q36_fa.cuh (тогда ссылка на
   чужой файл - только происхождение, и её надо перевести на существующий артефакт), и ищем файл по
   всем веткам форка.
2. llama.cpp #31850: какие файлы в PR и полный текст теста - чтобы понять, ловит ли он гонку,
   о которой говорит тело PR, или только "запуск прошёл".
3. Там же - есть ли в PR ASCII-огрехи и std::getenv без <cstdlib>.

Только GET. Ничего не отправляет, компиляцию и GPU не трогает.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import re
import subprocess
import sys
import time

RAW = "https://raw.githubusercontent.com"
API = "https://api.github.com"
SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
TMP = pathlib.Path(r"E:\tmp")
HDR = "User-Agent: strata-pr-review"


def curl(url: str, dst: pathlib.Path) -> str | None:
    last = None
    for wait in (0, 2, 5, 10, 20):
        if wait:
            time.sleep(wait)
        try:
            subprocess.run(["curl", "-fsSL", "--max-time", "150", "-H", HDR, "-o", str(dst), url], check=True)
            return dst.read_text(encoding="utf-8", errors="replace")
        except subprocess.CalledProcessError as e:
            last = e
    print(f"МЕРКА НЕ СНИТА: {url} -> curl rc {last.returncode if last else '?'}", file=sys.stderr)
    return None


def main() -> int:
    lines = [f"# Цели ссылок и текст теста (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]
    fails = 0

    # 1. mma16816 в нашем заголовке
    hdr = TMP / "tgt-q36_fa.cuh"
    t = curl(f"{RAW}/bahooo22/Strata/pr-fa-mma/src/qwen35/q36_fa.cuh", hdr)
    if t is None:
        fails += 1
    else:
        src = t.splitlines()
        hits = [i for i, ln in enumerate(src, 1) if re.search(r"mma16816|asm volatile", ln)]
        lines.append(f"- q36_fa.cuh ({len(src)} строк): mma16816/asm volatile на строках {hits[:16]}")
        d = [i for i, ln in enumerate(src, 1) if "mma16816" in ln and ("__device__" in ln or "inline" in ln)]
        for i in d[:2]:
            for j in range(i, min(i + 18, len(src))):
                lines.append(f"  {j+1:5d} | {src[j].rstrip()[:150]}")
        lines.append("")

    # 2. где живет qsa_prompt_attn.cu - по веткам форка
    br = curl(f"{API}/repos/bahooo22/Strata/branches?per_page=100", TMP / "tgt-branches.json")
    if br is None:
        fails += 1
    else:
        names = [b["name"] for b in json.loads(br)]
        lines.append(f"- веток в bahooo22/Strata: {len(names)} (первые 40): {names[:40]}")
        cands = [n for n in names if re.search(r"qsa|prompt|attn", n)] or names[:8]
        for n in cands[:8]:
            got = curl(f"{RAW}/bahooo22/Strata/{n}/src/qwen35/qsa_prompt_attn.cu", TMP / f"tgt-qsa-{n}.cu")
            lines.append(f"  - src/qwen35/qsa_prompt_attn.cu @ {n}: "
                         + (f"ЕСТЬ, {len(got.splitlines())} строк" if got else "нет"))
            if got:
                for i, ln in enumerate(got.splitlines(), 1):
                    if 55 <= i <= 75 and ln.strip():
                        lines.append(f"      {i:4d} | {ln.rstrip()[:130]}")
                break
        lines.append("")

    # 3. llama #31850 - файлы PR и полный текст теста
    pr = curl(f"{API}/repos/ggml-org/llama.cpp/pulls/31850/files?per_page=100", TMP / "tgt-31850-files.json")
    if pr is None:
        fails += 1
    else:
        files = json.loads(pr)
        head = curl(f"{API}/repos/ggml-org/llama.cpp/pulls/31850", TMP / "tgt-31850.json")
        headj = json.loads(head) if head else {}
        lines.append(f"- #31850 head: {headj.get('head', {}).get('label')} sha {headj.get('head', {}).get('sha')}")
        lines.append(f"- файлов {len(files)}:")
        for f in files:
            lines.append(f"    {f['filename']} +{f['additions']} -{f['deletions']} статус {f['status']}")
        lines.append("")
        for f in files:
            if "test" in f["filename"] or "CMakeLists" in f["filename"]:
                lines.append(f"#### patch {f['filename']}")
                for ln in (f.get("patch") or "").splitlines():
                    lines.append("  " + ln[:190])
                lines.append("")

    dig = "\n".join(lines) + "\n"
    out = SESS / f"pr-code-targets-{dt.date.today():%Y-%m-%d}.md"
    out.write_text(dig, encoding="utf-8")
    print(f"дайджест: {out} строк {dig.count(chr(10))} байт {len(dig.encode('utf-8'))} провалов {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
