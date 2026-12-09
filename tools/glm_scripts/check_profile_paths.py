"""Проверка существования exe, моделей и токенизаторов для черновиков профилей.

Запуск: python check_profile_paths.py
Коды выхода: 0 — всё на месте, 1 — есть отсутствующие пути.
"""

import os
import sys

CHECKS = [
    ("exe strata (C:)", "C:/Projects/Strata-3060Ti/engine/build/strata-q36.exe", "file"),
    ("exe strata (E:)", "E:/eXample/Documents/Source/Github/Strata-3060Ti/engine/build/strata-q36.exe", "file"),
    ("exe llama (C:/Projects/Strata-3060Ti/llama-master)", "C:/Projects/Strata-3060Ti/llama-master/build-master/bin/llama-server.exe", "file"),
    ("exe llama (C:/Projects/llama-master)", "C:/Projects/llama-master/build-master/bin/llama-server.exe", "file"),
    ("exe llama (E: Github)", "E:/eXample/Documents/Source/Github/Strata-3060Ti/llama-master/build-master/bin/llama-server.exe", "file"),
    ("gate_ram.ps1", "C:/Projects/Strata-3060Ti/harness/scripts/gate_ram.ps1", "file"),
    ("gate_ram.ps1 (E:)", "E:/eXample/Documents/Source/Github/Strata-3060Ti/harness/scripts/gate_ram.ps1", "file"),
    ("model heretic Q4_K_M", "D:/Strata/models/llmfan46/Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf", "file"),
    ("model llmfan Q5_K_S", "D:/Strata/models/llmfan46/Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-Q5_K_S.gguf", "file"),
    ("model HauhauCS IQ4_XS", "D:/Strata/models/HauhauCS/Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf", "file"),
    ("model KAT IQ4_XS", "D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf", "file"),
    ("tokenizer qwen36-heretic", "D:/Strata/packs/qwen36-heretic/tokenizer", "dir"),
    ("tokenizer qwen36-mtp-q5", "D:/Strata/packs/qwen36-mtp-q5/tokenizer", "dir"),
    ("tokenizer qwen36-hauhaucs", "D:/Strata/packs/qwen36-hauhaucs/tokenizer", "dir"),
    ("tokenizer qwen36-iq4xs", "D:/Strata/packs/qwen36-iq4xs/tokenizer", "dir"),
]


def human(n: float) -> str:
    for unit in ("Б", "КиБ", "МиБ", "ГиБ"):
        if n < 1024:
            return f"{n:.2f} {unit}"
        n /= 1024
    return f"{n:.2f} ТиБ"


def main() -> int:
    missing = 0
    for label, path, kind in CHECKS:
        if kind == "file":
            ok = os.path.isfile(path)
            detail = human(os.path.getsize(path)) if ok else ""
        else:
            ok = os.path.isdir(path)
            if ok:
                entries = sorted(os.listdir(path))
                detail = f"{len(entries)} файлов: " + ", ".join(entries[:6])
                if len(entries) > 6:
                    detail += ", ..."
            else:
                detail = ""
        status = "ЕСТЬ" if ok else "НЕТ"
        if not ok:
            missing += 1
        print(f"[{status}] {label}\n        {path}\n        {detail}")
    print(f"\nИтого отсутствующих: {missing}")
    return 0 if missing == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
