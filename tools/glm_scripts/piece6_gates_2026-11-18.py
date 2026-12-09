"""Гейты куска 6 (носитель замера), все без GPU.

    python piece6_gates_2026-11-18.py            # гейты 1, 3, 4
    python piece6_gates_2026-11-18.py --only 1   # один гейт

Гейт 2 (смоук формата на модели с D: SSD) GPU-прогон и без слова пользователя не запускается;
скрипт печатает готовую команду, но не выполняет её.

Коды выхода: 0 — все снятые гейты зелёные, 1 — есть провал, 2 — проверка не состоялась
(нет файла-носителя, не читается вход).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys

STAND = pathlib.Path(r"C:\Projects\Strata-3060Ti")
RESEARCH = STAND / "docs" / "scripts" / "research"
SERIES = RESEARCH / "series_report.py"
BENCH = RESEARCH / "bench_dialog.py"
GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-18_session")
MODEL_HDD = r"G:/Strata+Llama/Models/llmfan46/Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf"
MODEL_SSD = r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"

FAILS: list[str] = []
OUT: list[str] = []


def say(line: str) -> None:
    OUT.append(line)
    print(line, flush=True)


def run(cmd: list[str]) -> tuple[int, str]:
    proc = subprocess.run(cmd, capture_output=True)
    text = proc.stdout.decode("utf-8", "replace") + proc.stderr.decode("utf-8", "replace")
    return proc.returncode, text


def gate1() -> None:
    say("=== гейт 1: series_report --selftest (прежние восемь полей не сломаны) ===")
    for path in (SERIES, BENCH):
        if not path.is_file():
            say(f"ПРОВАЛ МЕРКИ: нет файла {path}")
            FAILS.append("гейт 1: носитель не найден")
            return
    rc, text = run([sys.executable, "-X", "utf8", str(SERIES), "--selftest"])
    say(text.rstrip())
    say(f"rc={rc}")
    if rc:
        FAILS.append(f"гейт 1: selftest rc={rc}")


def llama_procs() -> int:
    """Сколько процессов llama-server.exe живёт сейчас — по tasklist, без портов."""
    proc = subprocess.run(["tasklist", "/FI", "IMAGENAME eq llama-server.exe", "/NH"],
                          capture_output=True, text=True, errors="replace")
    if proc.returncode:
        return -1
    return sum(1 for line in proc.stdout.splitlines() if "llama-server.exe" in line.lower())


def gate3() -> None:
    """Отказ по HDD обязан случиться ДО старта сервера: rc=3, журнал и процессы не тронуты."""
    say("=== гейт 3: отказ по модели на HDD, сервер не поднят ===")
    log = pathlib.Path(r"E:\tmp\dialog-llama.log")
    mtime_before = log.stat().st_mtime_ns if log.exists() else None
    procs_before = llama_procs()
    say(f"журнал {log.name}: mtime={mtime_before}; процессов llama-server.exe до прогона={procs_before}")
    if procs_before < 0:
        FAILS.append("гейт 3: tasklist не ответил — проверка не состоялась")
        return
    rc, text = run([sys.executable, "-X", "utf8", str(BENCH), "--model", MODEL_HDD,
                    "--ctx", "4096", "--fill", "1024", "--n", "8", "--turns", "1",
                    "--port", "8899", "--tag", "gate3-hdd-refusal"])
    say(text.rstrip())
    say(f"rc={rc}")
    if rc != 3:
        FAILS.append(f"гейт 3: ожидался rc=3, получено rc={rc}")
    if "media=HDD" not in text:
        FAILS.append("гейт 3: в отказе нет media=HDD")
    if "drive=G:" not in text:
        FAILS.append("гейт 3: в отказе нет drive=G:")
    mtime_after = log.stat().st_mtime_ns if log.exists() else None
    procs_after = llama_procs()
    say(f"журнал после отказа: mtime={mtime_after}; процессов llama-server.exe={procs_after}")
    if mtime_after != mtime_before:
        FAILS.append("гейт 3: журнал замера перезаписан — сервер запускался")
    if procs_after != procs_before:
        FAILS.append(f"гейт 3: число процессов llama-server.exe изменилось "
                     f"({procs_before} -> {procs_after}) — сервер запускался")
    for marker in ("register_models", "model loaded", "listening on"):
        if marker in text:
            FAILS.append(f"гейт 3: в выводе есть след старта сервера {marker!r}")


def gate4(journal: pathlib.Path | None = None) -> None:
    """Саботаж: строка без disk обязана отвечать отличимо, а полная — проходить."""
    say("=== гейт 4: саботаж носителя (убранный disk) ===")
    import importlib.util
    spec = importlib.util.spec_from_file_location("series_report_mod", SERIES)
    mod = importlib.util.module_from_spec(spec)
    # Python 3.14 разбирает аннотации dataclass через sys.modules[cls.__module__]:
    # без регистрации модуля exec_module падает на @dataclass.
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    full = json.loads(mod.CARRIER_FULL_LINE)
    no_disk = {k: v for k, v in full.items() if k != "disk"}
    GLM.mkdir(parents=True, exist_ok=True)
    ok_file = GLM / "gate4-carrier-full.jsonl"
    bad_file = GLM / "gate4-carrier-nodisk.jsonl"
    old_file = GLM / "gate4-carrier-old.jsonl"
    ok_file.write_text(json.dumps(full, ensure_ascii=False) + "\n", encoding="utf-8")
    bad_file.write_text(json.dumps(no_disk, ensure_ascii=False) + "\n", encoding="utf-8")
    old_line = {"tag": "gate4-old", "turn": 1, "sha": "aaaa111122223333", "prompt_n": 4096,
                "cached_n": 0, "pp": 900.0, "tg": 20.0, "n_predict": 8}
    old_file.write_text(json.dumps(old_line, ensure_ascii=False) + "\n", encoding="utf-8")

    rc_ok, text_ok = run([sys.executable, "-X", "utf8", str(SERIES), str(ok_file), "--need-carrier"])
    say(f"полный носитель: rc={rc_ok}")
    say(text_ok.rstrip())
    if rc_ok:
        FAILS.append(f"гейт 4: полный носитель не пройден (rc={rc_ok}) — мерка слепая")
    rc_bad, text_bad = run([sys.executable, "-X", "utf8", str(SERIES), str(bad_file), "--need-carrier"])
    say(f"без disk: rc={rc_bad}")
    say(text_bad.rstrip())
    if rc_bad == 0:
        FAILS.append("гейт 4: строка без disk принята — саботаж не ловится")
    if "disk" not in text_bad:
        FAILS.append("гейт 4: пропущенное поле не названо по имени")
    rc_old, text_old = run([sys.executable, "-X", "utf8", str(SERIES), str(old_file), "--need-carrier"])
    say(f"старый формат (без всех полей носителя): rc={rc_old}")
    if rc_old == 0:
        FAILS.append("гейт 4: журнал старого формата принят как годный к дельте")
    rc_plain, _ = run([sys.executable, "-X", "utf8", str(SERIES), str(bad_file)])
    say(f"тот же журнал БЕЗ --need-carrier: rc={rc_plain} (прежний режим не меняется)")
    if rc_plain:
        FAILS.append(f"гейт 4: прежний режим стал падать (rc={rc_plain})")

    if journal is None:
        say("реальной копии журнала нет (её даёт гейт 2) — саботаж проверен на фикстуре формата")
        return
    lines = []
    for ln in journal.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            data = json.loads(ln)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and data.get("turn") == 1:
            lines.append(data)
    if not lines:
        FAILS.append(f"гейт 4: в {journal} нет хода 1 — саботаж по настоящему журналу не снят")
        return
    real_full = lines[0]
    real_nodisk = {k: v for k, v in real_full.items() if k != "disk"}
    real_file = GLM / "gate4-real-nodisk.jsonl"
    real_file.write_text(json.dumps(real_nodisk, ensure_ascii=False) + "\n", encoding="utf-8")
    rc_real, text_real = run([sys.executable, "-X", "utf8", str(SERIES), str(real_file),
                              "--need-carrier"])
    say(f"копия настоящего журнала {journal.name} без disk: rc={rc_real}")
    say(text_real.rstrip())
    if rc_real == 0 or "disk" not in text_real:
        FAILS.append("гейт 4: саботаж на копии настоящего журнала не пойман")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", type=int, choices=(1, 3, 4))
    ap.add_argument("--journal", help="копия настоящего журнала с полем disk (даёт её гейт 2)")
    a = ap.parse_args()
    journal = pathlib.Path(a.journal) if a.journal else None
    if journal is not None and not journal.is_file():
        say(f"журнал не найден: {journal}")
        return 2
    for n, fn in ((1, gate1), (3, gate3), (4, lambda: gate4(journal))):
        if a.only in (None, n):
            fn()
    say("=== команда гейта 2 (GPU, НЕ запущена) ===")
    say(f'python -X utf8 "{BENCH}" --model "{MODEL_SSD}" --ctx 8192 --fill 2048 '
        f'--ncmoe 8 --n 8 --turns 1 --port 8898 --tag piece6-smoke')
    say("ИТОГ: провалов=" + str(len(FAILS)))
    for f in FAILS:
        say("  ПРОВАЛ: " + f)
    GLM.mkdir(parents=True, exist_ok=True)
    (GLM / "piece6-gates-offline.txt").write_text("\n".join(OUT) + "\n", encoding="utf-8")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
