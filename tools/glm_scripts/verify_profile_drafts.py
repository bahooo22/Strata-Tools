"""Мерка корректности черновиков профилей: экранирование, пути, согласованность окна/порта.

Сравнивает распарсенные значения before_load/log каждого черновика с эталонным
профилем harness/config/strata-kat-iq4xs-96k-super-main-fa.json (только число RAM
в гейте отличается) и проверяет, что пути существуют, порты не пересекаются
с существующими профилями, а --max-context соответствует имени файла.
Ничего не пишет и не запускает.
"""

import glob
import json
import os
import re
import sys

DRAFTS = r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session\profiles-drafts"
TEMPLATE = r"C:\Projects\Strata-3060Ti\harness\config\strata-kat-iq4xs-96k-super-main-fa.json"
EXISTING = r"C:\Projects\Strata-3060Ti\harness\config\*.json"
WINDOWS = {"64k": 65536, "80k": 81920, "96k": 98304, "128k": 131072, "160k": 163840}

problems = []
notes = []

with open(TEMPLATE, encoding="utf-8") as fh:
    tpl = json.load(fh)

tpl_before = tpl["before_load"]
tpl_log_dir = os.path.dirname(tpl["log"])

used_ports = {}
for p in glob.glob(EXISTING):
    with open(p, encoding="utf-8") as fh:
        used_ports[json.load(fh).get("port")] = os.path.basename(p)

print("Занятые порты существующими профилями harness:")
for port in sorted(x for x in used_ports if x):
    print(f"  {port}  <- {used_ports[port]}")

# порты, зашитые в research-скрипты docs/scripts (ручные прогоны) — тоже считаются занятыми
script_ports = {}
for p in glob.glob(r"C:\Projects\Strata-3060Ti\docs\scripts\**\*.py", recursive=True):
    text = open(p, encoding="utf-8", errors="replace").read()
    for m in re.finditer(r'^PORT\s*=\s*(\d{4})$', text, re.M):
        script_ports[int(m.group(1))] = os.path.relpath(p, r"C:\Projects\Strata-3060Ti")
print("Дополнительно занято в docs/scripts (PORT = ...):")
for port in sorted(script_ports):
    print(f"  {port}  <- {script_ports[port]}")
used_ports.update({k: v for k, v in script_ports.items() if k not in used_ports})

jsons = sorted(glob.glob(os.path.join(DRAFTS, "*.json")))
bats = sorted(glob.glob(os.path.join(DRAFTS, "*.bat")))
print(f"\nЧерновиков: JSON {len(jsons)}, bat {len(bats)}")

draft_ports = {}
for path in jsons:
    name = os.path.basename(path)[:-5]
    win = name.rsplit("-", 1)[1]
    with open(path, encoding="utf-8") as fh:
        prof = json.load(fh)

    # 1. экранирование before_load: совпадает с шаблоном с точностью до числа RAM
    ram = re.search(r"(\d+)\s*$", prof["before_load"])
    ram = ram.group(1) if ram else "?"
    expect_before = re.sub(r"\s\d+\s*$", f" {ram}", tpl_before)
    if prof["before_load"] != expect_before:
        problems.append(f"{name}: before_load отличается от шаблона\n    получено: {prof['before_load']}\n    ожидание: {expect_before}")

    # 2. существование скрипта гейта по распарсенному пути
    gate_path = re.search(r'-File\s+"(.*?)"', prof["before_load"])
    if not gate_path:
        problems.append(f"{name}: в before_load не читается путь к gate_ram.ps1 (экранирование)")
    elif not os.path.exists(gate_path.group(1)):
        problems.append(f"{name}: gate_ram.ps1 по распарсенному пути не найден: {gate_path.group(1)}")

    # 3. log: каталог как у шаблона, имя = имя профиля
    if os.path.dirname(prof["log"]) != tpl_log_dir:
        problems.append(f"{name}: каталог лога не совпадает с шаблоном: {os.path.dirname(prof['log'])}")
    if os.path.basename(prof["log"]) != f"{name}.log":
        problems.append(f"{name}: имя файла лога != имени профиля: {prof['log']}")

    # 4. пути exe/модели/токенизатора существуют
    for key in ("exe", "cwd", "tokenizer"):
        if not os.path.exists(prof[key]):
            problems.append(f"{name}: {key} не существует: {prof[key]}")
    args = prof["args"]
    gguf = args[args.index("--native") + 1]
    if not os.path.exists(gguf):
        problems.append(f"{name}: модель не существует: {gguf}")
    for d in prof["lib_dirs"]:
        if not os.path.isdir(d):
            problems.append(f"{name}: lib_dir отсутствует: {d}")

    # 5. окно и имя
    if args[args.index("--max-context") + 1] != str(WINDOWS[win]):
        problems.append(f"{name}: --max-context != окну в имени: {args[args.index('--max-context') + 1]}")

    # 6. обязательные флаги по ТЗ
    for flag, val in (("--chunk", "128"), ("--batch", "1"), ("--prefill", "2048"),
                      ("--mtp", "0"), ("--kv-type", "q4_0")):
        if flag not in args:
            problems.append(f"{name}: нет флага {flag}")
        elif args[args.index(flag) + 1] != val:
            problems.append(f"{name}: {flag} = {args[args.index(flag) + 1]}, ожидалось {val}")
    if "--no-graph" not in args:
        problems.append(f"{name}: нет --no-graph")

    # 7. порты черновиков уникальны и не заняты
    port = prof["port"]
    if port in draft_ports:
        problems.append(f"{name}: порт {port} уже занят черновиком {draft_ports[port]}")
    draft_ports[port] = name
    if port in used_ports:
        problems.append(f"{name}: порт {port} уже используется {used_ports[port]}")

    # 9. порог гейта достижим: пик свободного RAM 21.8 ГиБ (замер 30.10 в gate_ram.ps1)
    if int(ram) > 21:
        notes.append(f"{name}: before_load требует {ram} ГиБ свободного RAM — выше замера пика 21.8, "
                     f"профиль не загрузится")

    # 10. env
    if prof.get("env", {}).get("STRATA_Q36_FA_LAYER") != "all":
        notes.append(f"{name}: env FA/super-chunk отсутствует или иной")

for path in bats:
    name = os.path.basename(path)
    parts = name[:-4].replace("run_llama_", "")
    model, win = parts.rsplit("_", 1)
    raw = open(path, "rb").read()
    if not raw.startswith(b"@echo off\r\n"):
        problems.append(f"{name}: первая строка/перенос не CRLF '@echo off'")
    text = raw.decode("utf-8")
    for needle in ("llama-server.exe", "--load-mode none", "-ctk q4_0", "-ctv q4_0",
                   "-fa on", f"-c {WINDOWS[win]}", "--n-cpu-moe", "-ub", "--alias"):
        if needle not in text:
            problems.append(f"{name}: в тексте нет {needle!r}")
    if f"{model}-{win}" not in text:
        problems.append(f"{name}: alias не соответствует имени файла")
    srv = re.search(r'set "SERVER=(.+)"', text)
    mdl = re.search(r'set "MODEL=(.+)"', text)
    if not srv or not os.path.exists(srv.group(1)):
        problems.append(f"{name}: SERVER путь не читается/не существует: {srv.group(1) if srv else None}")
    if not mdl or not os.path.exists(mdl.group(1)):
        problems.append(f"{name}: MODEL путь не читается/не существует: {mdl.group(1) if mdl else None}")
    if "\n" in text.replace("\r\n", ""):
        problems.append(f"{name}: есть lone LF (bat должен быть строго CRLF)")

print("\n=== Замечания (не блокирующие) ===")
for n in notes:
    print("  ", n)
print("\n=== Проблемы ===")
if problems:
    for p in problems:
        print("  [FAIL]", p)
    sys.exit(1)
print("  нет")
