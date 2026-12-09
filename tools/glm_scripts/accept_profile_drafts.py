"""Приёмка черновиков профилей помощницы: JSON, пути, флаги llama, коллизии портов.

    python accept_profile_drafts.py

Черновики: glm/2026-11-08_session/profiles-drafts/*.json|*.bat
Действующие профили: C:/Projects/Strata-3060Ti/harness/config/*.json (эталоны портов).
Ничего не запускает: только статическая проверка.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

DRAFTS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session\profiles-drafts")
CFG = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\config")
LLAMA_CFG = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\gateway\config.json")

problems: list[str] = []
info: list[str] = []

used: dict[int, str] = {}
for p in sorted(CFG.glob("*.json")):
    try:
        port = json.loads(p.read_text(encoding="utf-8")).get("port")
    except Exception as e:  # noqa: BLE001
        problems.append(f"{p.name}: битый JSON — {e}")
        continue
    if port:
        used.setdefault(int(port), p.name)
for slug, prof in (json.loads(LLAMA_CFG.read_text(encoding="utf-8")).get("profiles") or {}).items():
    if prof.get("port"):
        used.setdefault(int(prof["port"]), f"gateway:{slug}")
info.append(f"занятые порты в действующих профилях: {sorted(used)}")

for p in sorted(DRAFTS.glob("*.json")):
    d = json.loads(p.read_text(encoding="utf-8"))
    tag = p.name
    for key in ("exe", "tokenizer", "log"):
        val = d.get(key)
        if key == "log":
            if val and not pathlib.Path(val).parent.exists():
                problems.append(f"{tag}: каталог лога отсутствует: {val}")
            continue
        if not val or not pathlib.Path(val).exists():
            problems.append(f"{tag}: {key} не найден: {val}")
    args = d.get("args") or []
    if "--native" in args:
        model = pathlib.Path(args[args.index("--native") + 1])
        info.append(f"{tag}: модель {model.name} {'ЕСТЬ' if model.exists() else 'НЕТ'} "
                    f"{model.stat().st_size / 2**30:.2f} ГиБ" if model.exists() else f"{tag}: модели НЕТ: {model}")
        if model.exists() and not model.suffix.lower() == ".gguf":
            problems.append(f"{tag}: --native не .gguf: {model}")
    known = {"--max-context", "--chunk", "--batch", "--no-graph", "--prefill", "--mtp", "--draft-vocab",
             "--kv-type", "--vram-reserve-mib", "--att-mb", "--native", "--serve", "--port", "--model-path",
             "--threads", "--moe-cache-mib", "--tokenizer"}
    for i, a in enumerate(args):
        if a.startswith("--") and a not in known:
            problems.append(f"{tag}: неизвестный флаг Strata: {a}")
    pairs = {"--max-context": 0, "--chunk": 0, "--prefill": 0, "--mtp": 0, "--kv-type": 0}
    for a in args:
        if a in pairs:
            pairs[a] += 1
    if pairs["--max-context"] != 1 or pairs["--prefill"] != 1:
        problems.append(f"{tag}: нарушено число вхождений ключевых флагов: {pairs}")
    port = int(d.get("port") or 0)
    if not port:
        problems.append(f"{tag}: нет port")
    owner = used.get(port)
    if owner:
        problems.append(f"{tag}: порт {port} уже занят {owner}")
    else:
        used[port] = tag
    for lib in d.get("lib_dirs") or []:
        if not pathlib.Path(lib).exists():
            problems.append(f"{tag}: lib_dir не найден: {lib}")
    if d.get("before_load"):
        m = re.search(r'"([^"]+\.ps1)"', d["before_load"])
        if m and not pathlib.Path(m.group(1)).exists():
            problems.append(f"{tag}: gate_ram.ps1 не найден: {m.group(1)}")
    env = d.get("env") or {}
    info.append(f"{tag}: port={port} ctx={args[args.index('--max-context') + 1]} "
                f"mtp={args[args.index('--mtp') + 1] if '--mtp' in args else '-'} "
                f"kv={args[args.index('--kv-type') + 1] if '--kv-type' in args else '-'} "
                f"reserve={args[args.index('--vram-reserve-mib') + 1] if '--vram-reserve-mib' in args else '-'} "
                f"env={env}")

for p in sorted(DRAFTS.glob("*.bat")):
    txt = p.read_text(encoding="utf-8", errors="replace")
    tag = p.name
    for path in re.findall(r'[A-Za-z]:\\\\?[^"\s]+?\.(?:gguf|exe)', txt.replace("\\\\", "\\")):
        if not pathlib.Path(path).exists():
            problems.append(f"{tag}: путь не найден: {path}")
    if "-ngl" not in txt:
        problems.append(f"{tag}: llama bat без -ngl (останется CPU)")
    m = re.search(r"--(?:context|ctx)[= ](\d+)", txt)
    port = re.search(r"--port[= ](\d+)", txt)
    info.append(f"{tag}: ctx={'?' if not m else m.group(1)} port={'?' if not port else port.group(1)}")

print("\n".join(info))
print()
if problems:
    print(f"ПРОБЛЕМ {len(problems)}:")
    for q in problems:
        print(" -", q)
    sys.exit(1)
print("проблем нет")
