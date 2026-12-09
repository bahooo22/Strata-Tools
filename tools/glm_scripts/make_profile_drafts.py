"""Генератор черновиков профилей Страты и bat-скриптов llama для трёх моделей.

Ничего не запускает: только пишет файлы в 2026-11-08_session/profiles-drafts/.
Запуск: python make_profile_drafts.py
После записи каждый JSON проверяется через json.tool.
"""

import json
import os
import subprocess
import sys

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   "..", "2026-11-08_session", "profiles-drafts")
OUT = os.path.normpath(OUT)

WINDOWS = {"64k": 65536, "80k": 81920, "96k": 98304, "128k": 131072, "160k": 163840}

EXE_STRATA = "C:\\Projects\\Strata-3060Ti\\engine\\build\\strata-q36.exe"
CWD_STRATA = "C:\\Projects\\Strata-3060Ti\\engine"
LIB_DIRS = [
    "E:\\eXample\\Documents\\Source\\Github\\Strata-3060Ti\\engine\\build",
    "F:\\CUDA\\cuda-13.3\\bin",
]
GATE = ("powershell -NoProfile -ExecutionPolicy Bypass -File "
        '"E:\\eXample\\Documents\\Source\\Github\\Strata-3060Ti\\harness'
        '\\scripts\\gate_ram.ps1" {ram}')
LOG_DIR = "E:\\eXample\\Documents\\Source\\Github\\Strata-3060Ti\\harness\\logs"

MODELS = {
    "heretic-q4km": {
        "gguf": "D:\\Strata\\models\\llmfan46\\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf",
        "tokenizer": "D:\\Strata\\packs\\qwen36-heretic\\tokenizer",
        "size_gib": 19.78,
        "windows": ["64k", "80k", "96k", "128k", "160k"],
        "gate_ram": 20,
    },
    "llmfan-q5": {
        "gguf": "D:\\Strata\\models\\llmfan46\\Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-Q5_K_S.gguf",
        "tokenizer": "D:\\Strata\\packs\\qwen36-mtp-q5\\tokenizer",
        "size_gib": 22.91,
        "windows": ["96k", "128k", "160k"],
        # 22.91 ГиБ файла целиком в RAM не влезает: пик свободного RAM 21.8 ГиБ (замер 30.10
        # в комментарии gate_ram.ps1). Существующий strata-llmfan-q5-80k.json использует 18.
        "gate_ram": 18,
    },
    "hauhaucs-iq4xs": {
        "gguf": "D:\\Strata\\models\\HauhauCS\\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf",
        "tokenizer": "D:\\Strata\\packs\\qwen36-hauhaucs\\tokenizer",
        "size_gib": 17.44,
        "windows": ["64k", "96k", "160k"],
        "gate_ram": 18,
    },
}

# reserve по окнам: 768 для коротких, 1024 для длинных (по ТЗ «reserve 768/1024»)
RESERVE = {"64k": "768", "80k": "768", "96k": "768", "128k": "1024", "160k": "1024"}

# порты: 8082-8092 заняты профилями harness, 8093 и 8096 — research-скриптами
# (docs/scripts/research/check_include_usage.py, live_strata_128k.py), 8090-8095 назван
# диапазоном ручных запусков в docs/guides/context-windows.{ru,en}.md.
# Черновики берут блок 8097-8107: по мере репозитория он не упомянут нигде.
PORTS = {
    ("heretic-q4km", "64k"): 8097,
    ("heretic-q4km", "80k"): 8098,
    ("heretic-q4km", "96k"): 8099,
    ("heretic-q4km", "128k"): 8100,
    ("heretic-q4km", "160k"): 8101,
    ("llmfan-q5", "96k"): 8102,
    ("llmfan-q5", "128k"): 8103,
    ("llmfan-q5", "160k"): 8104,
    ("hauhaucs-iq4xs", "64k"): 8105,
    ("hauhaucs-iq4xs", "96k"): 8106,
    ("hauhaucs-iq4xs", "160k"): 8107,
}

# llama: (n-cpu-moe, -ub) по окнам. heretic Q4_K_M оптимум 28 на 48k (сетка 01.11),
# дальше вверх по окну; IQ4_XS оптимум 26 на 48k.
LLAMA_TUNE = {
    "heretic-q4km": {"64k": (26, 2048), "80k": (28, 2048), "96k": (28, 8192),
                     "128k": (30, 8192), "160k": (32, 8192)},
    "llmfan-q5": {"96k": (32, 8192), "128k": (32, 8192), "160k": (32, 8192)},
    "hauhaucs-iq4xs": {"64k": (26, 2048), "96k": (28, 8192), "160k": (32, 8192)},
}


def make_profile(model_key: str, win: str) -> str:
    m = MODELS[model_key]
    name = f"strata-{model_key}-{win}"
    args = [
        "--native", m["gguf"],
        "--max-context", str(WINDOWS[win]),
        "--chunk", "128",
        "--batch", "1",
        "--no-graph",
        "--prefill", "2048",
        "--mtp", "0",
        "--draft-vocab", "8192",
        "--kv-type", "q4_0",
        "--vram-reserve-mib", RESERVE[win],
        "--att-mb", "256",
    ]
    prof = {
        "exe": EXE_STRATA,
        "cwd": CWD_STRATA,
        "args": args,
        "tokenizer": m["tokenizer"],
        "model_name": f"{model_key}-{win}",
        "arch": "qwen35moe",
        "lib_dirs": LIB_DIRS,
        "log": f"{LOG_DIR}\\{name}.log",
        "port": PORTS[(model_key, win)],
        "lazy_load": True,
        "min_free_vram_mib": 6000,
        "before_load": GATE.format(ram=m["gate_ram"]),
        "before_load_strict": True,
        "before_load_timeout_s": 30,
        "env": {
            "STRATA_Q36_FA_LAYER": "all",
            "STRATA_Q36_SUPER_CHUNK": "4",
        },
    }
    path = os.path.join(OUT, f"{name}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(prof, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return path


def make_bat(model_key: str, win: str) -> str:
    m = MODELS[model_key]
    ncmoe, ub = LLAMA_TUNE[model_key][win]
    name = f"run_llama_{model_key}_{win}.bat"
    alias = f"{model_key}-{win}"
    ctx = WINDOWS[win]
    lines = [
        "@echo off",
        f"rem llama: модель {model_key} ({m['size_gib']} ГиБ), окно {win} ({ctx}),",
        f"rem KV q4_0, FA on, pinned (--load-mode none), --n-cpu-moe {ncmoe}, -ub {ub}.",
        f"rem Порт 8081, alias {alias}. ЧЕРНОВИК: в harness/scripts не класть, не запускать без сверки.",
        "rem",
        "rem Условия, при которых сняты опорные числа (источник: glm/2026-11-08_session/second-grid-sources.md):",
        "rem   оптимум --n-cpu-moe на 48k: IQ4_XS 26 (pp 484.7 / tg 30.89), heretic Q4_K_M 28 (325.0 / 28.38),",
        "rem   HauhauCS Q4_K_M 32 (382.9 / 25.30); на 24-32 слоя выше оптимума скорость падает, на 24 у IQ4_XS обвал.",
        "rem   -ub: 512 -> 2048 дало x2.6 pp на 80k; 4096 -> 8192 на 128k: pp 654.6 -> 831.7 (pinned), tg без потери;",
        "rem   -ub 16384 плато (834.7), -ub 128 роняет pp в 6 раз.",
        "rem Для окон 96k+ -ub 8192; для 64k/80k достаточно 2048.",
        "rem",
        "rem Приёмка (не запускать вслепую: старт 2-4 мин из-за веса модели в RAM):",
        f"rem   1) curl -s http://127.0.0.1:8081/v1/models  -> alias {alias}",
        "rem   2) harness/scripts/sum_moe_cache.py по логу: слоты экспертов не «0 of 256»",
        "rem   3) pp/tg мерить штатной командой профиля, не ручным curl",
        "setlocal",
        'set "CUDA_DIR=F:\\CUDA\\cuda-13.3"',
        'set "SERVER=C:\\Projects\\Strata-3060Ti\\llama-master\\build-master\\bin\\llama-server.exe"',
        f'set "MODEL={m["gguf"]}"',
        'if not exist "%SERVER%" (echo [FAIL] llama-server.exe not found & exit /b 1)',
        'if not exist "%MODEL%" (echo [FAIL] model not found: %MODEL% & exit /b 1)',
        'set "PATH=%CUDA_DIR%\\bin;%PATH%"',
        f'"%SERVER%" -m "%MODEL%" -c {ctx} --n-cpu-moe {ncmoe} -ngl 99 ^',
        f'  -ctk q4_0 -ctv q4_0 -fa on -ub {ub} -b 2048 --load-mode none ^',
        f'  --host 127.0.0.1 --port 8081 -t 6 -tb 8 --alias {alias}',
        "exit /b %errorlevel%",
        "",
    ]
    path = os.path.join(OUT, name)
    with open(path, "w", encoding="utf-8", newline="\r\n") as fh:
        fh.write("\n".join(lines))
    return path


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    written = []
    for model_key, m in MODELS.items():
        for win in m["windows"]:
            written.append(make_profile(model_key, win))
            written.append(make_bat(model_key, win))

    bad = []
    for path in sorted(written):
        if path.endswith(".json"):
            rc = subprocess.run([sys.executable, "-m", "json.tool", path],
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            if rc.returncode != 0:
                bad.append((path, rc.stderr.decode("utf-8", "replace")))

    print(f"Каталог: {OUT}")
    print(f"Записано файлов: {len(written)}")
    for p in sorted(written):
        print("  ", os.path.basename(p))
    if bad:
        print("\nJSON НЕВАЛИДЕН:")
        for p, err in bad:
            print("  ", os.path.basename(p), err)
        return 1
    print("\nВсе JSON провалидированы json.tool.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
