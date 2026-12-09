"""Установка профилей heretic/llmfan/HauhauCS из черновиков помощницы в harness/config.

Черновики лежат в glm/2026-11-08_session/profiles-drafts и описывают окно/флаги,
но пути в них местами указывают на прежний носитель проекта и на НЕпатченый
движок. heretic Q4_K_M грузится только сборкой с X(12) в STRATA_D_FMTS, поэтому
для профилей family=heretic обязательно подменяются exe/cwd/lib_dirs на
engine-q4kd. Выводится таблица параметров и проверка существования всех путей.

Запуск: python install_profiles.py [--dry] [--family heretic|llmfan|hauhaucs|all]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DRAFTS = Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session\profiles-drafts")
CONFIG = Path(r"C:\Projects\Strata-3060Ti\harness\config")
LOGS = Path(r"C:\Projects\Strata-3060Ti\harness\logs")
GATE = r"C:\Projects\Strata-3060Ti\harness\scripts\gate_ram.ps1"

# heretic Q4_K_M требует патченную сборку; остальные семьи работают на рабочем main.
PATCHED_EXE = Path(r"C:\Projects\Strata-3060Ti\engine-q4kd\build\strata-q36.exe")
PATCHED_ROOT = Path(r"C:\Projects\Strata-3060Ti\engine-q4kd")
MAIN_EXE = Path(r"C:\Projects\Strata-3060Ti\engine\build\strata-q36.exe")
MAIN_ROOT = Path(r"C:\Projects\Strata-3060Ti\engine")

# heretic и llmfan Q5 весят 19,8 и 22,9 ГиБ: гейт RAM обязан быть ниже, но не слишком низко.
RAM_GATE_MIB = {"heretic": 22, "llmfan": 24, "hauhaucs": 18}


def arg_value(args: list[str], flag: str) -> str | None:
    return args[args.index(flag) + 1] if flag in args else None


def rewrite(cfg: dict, family: str) -> dict:
    name = cfg["model_name"]
    root, exe = (PATCHED_ROOT, PATCHED_EXE) if family == "heretic" else (MAIN_ROOT, MAIN_EXE)
    cfg["exe"] = str(exe)
    cfg["cwd"] = str(root)
    cfg["lib_dirs"] = [str(root / "build"), r"F:\CUDA\cuda-13.3\bin"]
    cfg["log"] = str(LOGS / f"{name}.log")
    gate = RAM_GATE_MIB[family]
    cfg["before_load"] = (
        f'powershell -NoProfile -ExecutionPolicy Bypass -File "{GATE}" {gate}'
    )
    cfg["before_load_strict"] = True
    cfg["before_load_timeout_s"] = 30
    return cfg


def check(cfg: dict) -> list[str]:
    problems = []
    for key in ("exe", "cwd", "tokenizer"):
        if not Path(cfg[key]).exists():
            problems.append(f"{key} не существует: {cfg[key]}")
    for d in cfg.get("lib_dirs", []):
        if not Path(d).exists():
            problems.append(f"lib_dir не существует: {d}")
    model = arg_value(cfg["args"], "--native")
    if not model or not Path(model).exists():
        problems.append(f"модель не найдена: {model}")
    for flag in ("--max-context", "--kv-type", "--mtp", "--vram-reserve-mib"):
        if arg_value(cfg["args"], flag) is None:
            problems.append(f"нет обязательного флага {flag}")
    return problems


def selftest(cfg: dict) -> int:
    """Саботаж: битый exe и отсутствующий флаг должны ловиться, иначе проверка пустая."""
    bad = json.loads(json.dumps(cfg))
    bad["exe"] = str(Path(bad["exe"]).parent / "no-such-strata.exe")
    bad["args"] = [x for x in bad["args"] if x != "--kv-type"] + ["--kv-type", "q4_0"]
    misses = []
    if not any("exe" in p for p in check(bad)):
        misses.append("битый exe не пойман")
    bad["args"] = [x for x in bad["args"] if x not in ("--kv-type", "q4_0")]
    if not any("--kv-type" in p for p in check(bad)):
        misses.append("отсутствие --kv-type не поймано")
    print("саботаж-контроль: " + ("поймано обе поломки" if not misses else "; ".join(misses)))
    return 1 if misses else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true", help="только разбор и таблица, ничего не писать")
    ap.add_argument("--family", default="all", choices=["heretic", "llmfan", "hauhaucs", "all"])
    ap.add_argument("--selftest", action="store_true", help="проверить, что мерка ловит поломку")
    a = ap.parse_args()

    rows, broken, last_cfg = [], [], None
    for path in sorted(DRAFTS.glob("strata-*.json")):
        family = next((f for f in RAM_GATE_MIB if path.name.startswith(f"strata-{f}-")), None)
        if family is None or (a.family != "all" and family != a.family):
            continue
        cfg = rewrite(json.loads(path.read_text(encoding="utf-8")), family)
        last_cfg = cfg
        problems = check(cfg)
        args = cfg["args"]
        rows.append(
            (
                cfg["model_name"],
                arg_value(args, "--max-context"),
                arg_value(args, "--prefill"),
                arg_value(args, "--mtp"),
                arg_value(args, "--kv-type"),
                arg_value(args, "--vram-reserve-mib"),
                arg_value(args, "--att-mb"),
                (cfg.get("env") or {}).get("STRATA_Q36_SUPER_CHUNK"),
                (cfg.get("env") or {}).get("STRATA_Q36_FA_LAYER"),
                cfg["port"],
                "OK" if not problems else "; ".join(problems),
            )
        )
        broken.extend(problems)
        if not a.dry and not problems:
            (CONFIG / path.name).write_text(
                json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )

    head = ("profile", "ctx", "prefill", "mtp", "kv", "res", "att", "super", "fa", "port", "проверка")
    widths = [max([len(str(head[i]))] + [len(str(r[i])) for r in rows]) for i in range(len(head))]
    print("  ".join(head[i].ljust(widths[i]) for i in range(len(head))))
    for r in rows:
        print("  ".join(str(r[i]).ljust(widths[i]) for i in range(len(r))))
    print(f"\nпрофилей: {len(rows)}, поломок: {len(broken)}" + (" (dry-run)" if a.dry else ""))
    if a.selftest:
        return selftest(last_cfg)
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
