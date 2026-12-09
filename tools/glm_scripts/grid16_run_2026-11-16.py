"""Сетка максимального контекста на моделях с D: после синка 16.11 - генератор профилей и прогонщик.

    python grid16_run_2026-11-16.py --plan                 # таблица точек и откуда взяты параметры
    python grid16_run_2026-11-16.py --make [семейство,..]  # собрать прогонные профили в E:\\tmp\\grid16
    python grid16_run_2026-11-16.py --run heretic-q4km --legs strata,llama [--windows 64k,..] [--keep-going]
    python grid16_run_2026-11-16.py --run kat-iq4xs --tune --legs strata [--windows 160k]     # шаг 3
    python grid16_run_2026-11-16.py --run kat-iq4xs --ladder --reps 3 [--ladder-step 10240]   # шаг 4
    python grid16_run_2026-11-16.py --selftest
    python grid16_run_2026-11-16.py --report [jsonl]    # сводка pp/tg по артефакту дня
    python grid16_run_2026-11-16.py --reparse [jsonl]   # переснять pp/tg llama-ноги из её же логов

Лесенка идёт вверх по именам окон вне рамки («170k», «180k»): ctx_of/chars_of разворачивают
их в токены и символы по плотности рамки, а годность ступени мерится ГОРЯЧИМ временем
(prefill+gen) - пороги --min-pp/--min-tg/--max-hot-minutes, стоп на первом нарушении.

Зачем отдельный носитель, а не harness/scripts/grid_run.py: grid_run читает профили из
harness/config, а все 75 их `exe` ведут на build-деревья, удалённые 16.11 (мера -
glm/scripts/grid_preflight_2026-11-16.py). Мерить старым профилем = «измерение не состоялось».
live_strata.py принимает ПУТЬ к json вне репы, поэтому прогонные профили живут в E:\\tmp\\grid16,
а harness/config остаётся нетронутым.

Мерка одной точки Страты - штатный harness/scripts/live_strata.py (тот же VRAM-гейт, те же
фатальные метки, тот же срез master.txt). llama-нога - прямиком новым деревом сборки
F:\\tmp\\sync1622-build-llama\\bin (в stageexe 10 752 Б - загрузчик, не мера).

Порядок окон и остановка на первом НЕ-0 - как в grid_run.py: следующая точка на том же GPU
только добавит шума. RAM-гейт свой, ДО запуска движка: иначе before_load отказ вешает
live_strata в 60 ретраев по 5 с на каждую точку.
"""
from __future__ import annotations

import argparse
import ctypes
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

BUILD_DIR_FILE = pathlib.Path(r"E:\tmp\grid16\build-dir.txt")


def path_from_file(key: str) -> str:
    """Строка «КЛЮЧ=путь» файлом: тот же приём, что с окнами компиляции. Очереди 4-11 уже
    написаны и стартуют своими планировщиками, поэтому передавать сборку только переменной
    окружения значило бы либо править каждую очередь, либо молча снимать её на прежний exe."""
    if not BUILD_DIR_FILE.is_file():
        return ""
    for raw in BUILD_DIR_FILE.read_text(encoding="utf-8", errors="replace").splitlines():
        name, sep, value = raw.partition("=")
        if sep and name.split("#", 1)[0].strip().upper() == key:
            return value.split("#", 1)[0].strip()
    return ""


def env_path(var: str, default: pathlib.Path, file_key: str = "") -> pathlib.Path:
    """Сборка задаётся окружением, а без него - файлом: выбор движка по контрольному замеру
    не должен требовать правки носителя посреди съёмочного вечера. Окружение старше файла."""
    v = os.environ.get(var, "").strip() or (path_from_file(file_key) if file_key else "")
    return pathlib.Path(v) if v else default


STRATA_BUILD = env_path("STRATA_BUILD_DIR", pathlib.Path(r"F:\tmp\sync1622-build-strata"), "STRATA")
STRATA_EXE = STRATA_BUILD / "strata-q36.exe"
LLAMA_BIN = env_path("LLAMA_BIN_DIR", pathlib.Path(r"F:\tmp\sync1622-build-llama\bin"), "LLAMA")
CUDA_BIN = pathlib.Path(r"F:\CUDA\cuda-13.3\bin")
ENGINE = pathlib.Path(r"C:\Projects\Strata-3060Ti\engine")
VENV_PY = ENGINE / ".venv" / "Scripts" / "python.exe"
LIVE = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\scripts\live_strata.py")
MASTER = pathlib.Path(r"E:\tmp\master.txt")
# Девственный снимок промпта: добивка лесенки (extend_master) трогает только MASTER, а
# restoring обязан вернуть ровно то, чем мерилась рамка.
MASTER_BACKUP = pathlib.Path(r"E:\tmp\master.orig.txt")
PROF_DIR = pathlib.Path(r"E:\tmp\grid16")
GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
SESSION = GLM / f"{dt.date.today():%Y-%m-%d}_session"
PACKS = pathlib.Path(r"D:\Strata\packs")
D_MODELS = pathlib.Path(r"D:\Strata\models")

WINDOWS = ["64k", "80k", "96k", "128k", "160k"]
CTX = {"64k": 65536, "80k": 81920, "96k": 98304, "128k": 131072, "160k": 163840}
# Символы master.txt - те же, что в сетке 07.11 (CHARS в harness/scripts/grid_run.py),
# чтобы pp/tg были сопоставимы между моделями и с прежними сериями.
CHARS = {"64k": 190000, "80k": 230000, "96k": 260000, "128k": 380000, "160k": 440000}
PREFILL = "2048"
GPU_GATE_MIB = 300
# Приказ 19.11: съёмка только с D: SSD. heretic-q4km после переезда 16.11 лежит на G: (HDD),
# поэтому её точка отсекается гейтом `model_carrier_ok` до старта сервера - это ожидаемое
# поведение, а не поломка гейта: файл обязан вернуться на D:, иначе семейство не снимается.
MODEL_VOLUMES = ("D",)   # буква тома без двоеточия - так её отдаёт `Path.drive` после нормализации
FATAL_MARKS = ("does not fit on this graphics card", "Failed to load model", "cudaMalloc failed",
               "out of memory")
# att-mb / vram-reserve-mib / super-chunk по окнам - из живых профилей harness/config
# (мера --dump в grid_preflight_2026-11-16.py): heretic-q4km 768 до 96k и 1024 на 128k+,
# coder (KAT IQ4_XS) 512 на всех окнах, att 512 только на 160k, SUPER_CHUNK 8.
# ncmoe/ub llama-ноги: где есть батник run_llama_*.bat под эту модель и окно - его значения
# (помечено «бат»), где нет - минимум меры gguf_expert_sizes.py --calc по графе «прочее 675.0»
# (помечено «мера»); на 80k берётся минимум окна 96k (минимум растёт с окном).
FAMILIES: dict[str, dict] = {
    "heretic-q4km": {
        # 16.11 22:0x: файл переехал с D: на HDD (G:\Strata+Llama\Models\llmfan46, 19,78 ГиБ,
        # правка файла 30.10 13:14) - обратно его положить нечем: на D: свободно 14,1 ГиБ по мере
        # grid_preflight_2026-11-16.py. Путь абсолютный, а не D_MODELS / ..., потому что носитель
        # этого семейства отличается от остальных четырёх. Числа этой ноги НЕ сопоставимы с
        # SSD-семействами (правило «замеры только с SSD»; 09.11: 13 ГиБ pinned-весов с HDD дали
        # «server did not start» за health-таймаут).
        "model": pathlib.Path(r"G:\Strata+Llama\Models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf"),
        "pack": PACKS / "qwen36-heretic" / "tokenizer", "gate": 22, "super": "4",
        "att": "256", "res": {"64k": "768", "80k": "768", "96k": "768", "128k": "1024", "160k": "1024"},
        "llama": {"64k": ("33", "2048", "бат"), "80k": ("33", "2048", "бат"),
                  "96k": ("33", "2048", "бат"), "128k": ("33", "2048", "бат"),
                  "160k": ("33", "2048", "бат")},
        "base": "strata-heretic-q4km-96k",
    },
    "heretic-q5km": {
        "model": D_MODELS / "llmfan46" / "Qwen3.6-35B-A3B-uncensored-heretic-Q5_K_M.gguf",
        "pack": PACKS / "qwen36-mtp-q5" / "tokenizer", "gate": 24, "super": "4",
        "att": "256", "res": {"64k": "768", "80k": "768", "96k": "768", "128k": "1024", "160k": "1024"},
        "llama": {"64k": ("32", "2048", "бат"), "80k": ("32", "2048", "бат"),
                  "96k": ("33", "2048", "бат"), "128k": ("32", "2048", "бат"),
                  "160k": ("32", "2048", "бат")},
        "base": "strata-llmfan-q5-96k",
    },
    "kat-q5km": {
        "model": D_MODELS / "katcoder" / "KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-Q5_K_M-ssm-f32.gguf",
        "pack": PACKS / "qwen36-iq4xs" / "tokenizer", "gate": 24, "super": "4",
        "att": "256", "res": {"64k": "768", "80k": "768", "96k": "768", "128k": "1024", "160k": "1024"},
        "llama": {"64k": ("32", "2048", "бат"), "80k": ("32", "2048", "бат"),
                  "96k": ("32", "2048", "мера"), "128k": ("32", "2048", "бат"),
                  "160k": ("33", "2048", "мера")},
        "base": "strata-kat-q5-80k",
    },
    "huihui-q5km": {
        "model": D_MODELS / "katcoder" / "huihui-qwen3.6-35b-a3b-claude-4.7-opus-abliterated-q5_k_m-ssm-f32.gguf",
        # Мера --templates: шаблон внутри этого gguf (78c9fe670a12) не совпадает ни с одной
        # пачкой, а `tokenizer` в serve необязателен (server.py:10156) -> override не кладём,
        # движок берёт собственный шаблон модели.
        "pack": None, "gate": 24, "super": "4",
        "att": "256", "res": {"64k": "768", "80k": "768", "96k": "768", "128k": "1024", "160k": "1024"},
        "llama": {"64k": ("31", "2048", "мера"), "80k": ("31", "2048", "мера"),
                  "96k": ("31", "2048", "мера"), "128k": ("32", "2048", "мера"),
                  "160k": ("32", "2048", "мера")},
        "base": "strata-llmfan-q5-96k",
    },
    "kat-iq4xs": {
        "model": D_MODELS / "katcoder" / "KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf",
        "pack": PACKS / "qwen36-iq4xs" / "tokenizer", "gate": 18, "super": "8",
        "att": {"64k": "256", "80k": "256", "96k": "256", "128k": "256", "160k": "512"},
        "res": {w: "512" for w in WINDOWS},
        "llama": {"64k": ("28", "512", "бат"), "80k": ("28", "2048", "бат"),
                  "96k": ("32", "8192", "бат"), "128k": ("32", "8192", "бат"),
                  "160k": ("29", "2048", "мера")},
        "base": "strata-coder-96k",
    },
}

PP_TG = re.compile(r"read in (\d+) ms \(([\d.]+) tok/s\), (\d+) generated in (\d+) ms \(([\d.]+) tok/s\)")
# Сводка тайминга llama-ноги печатается с ПРАВОпричлененными числами:
#   prompt eval time =   72695.41 ms / 64651 tokens (    1.12 ms per token,   889.34 tokens per second)
# Прежний разбор требовал цифру сразу после скобки и не матчил ни одной строки - 15 точек
# ноги llama легли в артефакт без меры (проверено 16.11 на живых логах серии).
LLAMA_PP = re.compile(r"prompt eval time =\s*([\d.]+) ms\s*/\s*(\d+) tokens"
                      r"\s*\(\s*([\d.]+) ms per token,\s*([\d.]+) tokens per second\s*\)")
LLAMA_TG = re.compile(r"(?<!prompt )eval time =\s*([\d.]+) ms\s*/\s*(\d+) tokens"
                      r"\s*\(\s*([\d.]+) ms per token,\s*([\d.]+) tokens per second\s*\)")
MARKERS = ("super-chunk", "K-quant prompt kernels", "prompt experts on MMQ", "context ",
           "hybrid experts", "expert host memory", "warmed up", "does not fit")


def free_ram_gib() -> float:
    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

    st = MEMORYSTATUSEX()
    st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
        raise OSError("GlobalMemoryStatusEx не ответил")
    return st.ullAvailPhys / 2**30


def parse_vram_apps(stdout: str) -> tuple[int | None, bool]:
    """Разбор compute-строк nvidia-smi: (сумма численных used, есть ли [N/A]-строки).

    WDDM-графика (dwm/explorer/edge) отдаёт used_memory=[N/A] - драйвер не даёт
    per-process квоты; такие строки не сумма, а сигнал мерить карту целиком.
    """
    total = 0
    unknown = False
    for line in [l for l in stdout.splitlines() if l.strip()]:
        f = [x.strip() for x in line.split(",")]
        if len(f) != 2 or not f[0].isdigit():
            return None, unknown
        if f[1].isdigit():
            total += int(f[1])
        else:
            unknown = True
    return total, unknown


def vram_used_mib() -> int | None:
    try:
        p = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,used_memory",
                            "--format=csv,noheader,nounits"], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if p.returncode != 0:
        return None
    total, unknown = parse_vram_apps(p.stdout)
    if total is None:
        return None
    if not unknown:
        return total
    try:
        g = subprocess.run(["nvidia-smi", "--query-gpu=memory.used",
                            "--format=csv,noheader,nounits"], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
                           timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if g.returncode != 0:
        return None
    vals = [int(l.strip()) for l in g.stdout.splitlines() if l.strip().isdigit()]
    return max(vals) if vals else None


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def port_of(fam: str, win: str, leg: str) -> int:
    # Неизвестное окно (ступень лесенки) получает резервный слот len(WINDOWS): он не пересекается
    # ни с одной клеткой рамки, а ступени идут последовательно - один порт на серию достаточно.
    idx = list(FAMILIES).index(fam) * (len(WINDOWS) + 1) + (WINDOWS.index(win) if win in WINDOWS
                                                            else len(WINDOWS))
    return 8130 + idx * 2 + (0 if leg == "strata" else 1)


def ctx_of(win: str) -> int:
    """Окно: именованное из рамки или явное («170k», «174080») - для ступеней лесенки."""
    if win in CTX:
        return CTX[win]
    w = str(win).strip().lower()
    try:
        return int(float(w[:-1]) * 1024) if w.endswith("k") else int(w)
    except ValueError as exc:
        raise ValueError(f"окно {win!r} не разбирается: ждали «96k», «160k» или число токенов") from exc


def chars_of(win: str) -> int:
    """Длина промпта в символах. Для окон рамки - таблица 07.11 (сопоставимость с прежними
    сериями), для лесенки - та же плотность, что измерена на рамке: 190000/65536 = 2.90."""
    if win in CHARS:
        return CHARS[win]
    return int(round(ctx_of(win) * CHARS[WINDOWS[0]] / CTX[WINDOWS[0]]))


def ladder_chars(win: str) -> int:
    """Длина промпта для лесенки - плотность рамки (190000/65536 = 2.90 знака на токен) для ЛЮБОГО
    окна, включая именованные окна самой рамки.

    Таблица CHARS для 160k даёт 440000 знаков, а ступень над ней по chars_of - уже плотностью;
    в одном прогоне сравнились бы заполнения 0.90 и 0.97, и Δpp ступени был бы разницей
    заполнений, а не окон. Замер 16.11 показал и обратное: законные точки рамки имеют
    fill 0.881 (96k) и 0.945 (80k) при полном промпте - абсолютный порог заполнения краснит
    healthy точки, поэтому порог стал относительным к базовой ступени (см. FILL_TOL).
    """
    return int(round(ctx_of(win) * CHARS[WINDOWS[0]] / CTX[WINDOWS[0]]))


def master_len(path: pathlib.Path = MASTER) -> int:
    """Знаков в промпте ровно столько, сколько увидит live_strata (он читает тот же путь
    с errors="replace" и режет [:chars])."""
    return len(path.read_text(encoding="utf-8", errors="replace"))


def extend_master(need: int, path: pathlib.Path = MASTER,
                  backup: pathlib.Path = MASTER_BACKUP) -> tuple[int, str]:
    """Доводит промпт до `need` знаков повтором исходника; возвращает (знаков, изменены ли мы).

    Нужен для лесенки: в файле 430 080 знаков, а ступень 170k просит 504 688 - без добивки
    live_strata отдал бы тот же промпт, что и на 160k, и pp ступени мерил бы вместимость
    KV-кэша, а не скорость на заполненном окне (замер 16.11: CHARS["160k"]=440000 > файла).
    Префикс сохраняется байт-в-байт, поэтому прежние точки рамки остаются воспроизводимыми.
    Хвост от прерванного прогона (файл != эталон) возвращается к эталону ДО добивки.
    """
    if backup.is_file() and sha1(path) != sha1(backup):
        shutil.copyfile(backup, path)
    have = master_len(path)
    if have >= need:
        return have, "unchanged"
    base = (backup if backup.is_file() else path).read_text(encoding="utf-8", errors="replace")
    if not backup.is_file():
        shutil.copyfile(path, backup)
    text = base
    while len(text) < need:
        text += "\n\n" + base
    path.write_text(text[:need], encoding="utf-8", newline="\n")
    return need, "extended"


def restore_master(path: pathlib.Path = MASTER, backup: pathlib.Path = MASTER_BACKUP) -> bool:
    """Возврат эталонного промпта: рамка и лесенка не должны меряться разными файлами."""
    if not backup.is_file() or sha1(path) == sha1(backup):
        return False
    shutil.copyfile(backup, path)
    return True


def master_etalon_ok(path: pathlib.Path = MASTER, backup: pathlib.Path = MASTER_BACKUP) -> bool:
    """Промпт рамки тот же, что и на момент съёмки прежних точек.

    Инвариант держится эталонной копии, а не «копии быть не должно»: добивка лесенки
    (extend_master) создаёт копию, откатывает файл концом прогона, и копия остаётся
    побайтно равной живому файлу - это чистый случай, а не дефект. Дефект - живой файл,
    НЕ совпадающий с копией: значит прогон оборвался на добитом промпте и прежние клетки
    больше не воспроизводимы. Второй случай - копии нет и длина ровно 430 080 знаков
    (первоначальный файл E:\\tmp\\master.txt, мера 16.11: 444 169 байт = 430 080 знаков,
    путаница байтов и знаков стоила часа на ложную «затёртость»).
    """
    if not path.is_file():
        return False
    if backup.is_file():
        return sha1(path) == sha1(backup)
    return master_len(path) == 430_080


def value_of(args: list[str], flag: str) -> str | None:
    return args[args.index(flag) + 1] if flag in args and args.index(flag) + 1 < len(args) else None


def set_value(args: list[str], flag: str, value: str) -> list[str]:
    if flag in args:
        args[args.index(flag) + 1] = value
    else:
        args.extend([flag, value])
    return args


def make_profile(fam: str, win: str, att: str = "", super_n: str = "", reserve: str = "",
                 suffix: str = "") -> dict:
    """Профиль точки из живого профиля того же семейства: переложить exe на новую сборку,
    окно/att/res/super - по таблице, лог и порт - свои.

    att/super_n/reserve перебивают таблицу - этим же путём подбор (шаг 3) передаёт найденную
    комбинацию, не удваивая генератор. Для окна вне рамки (лесенка) базовые параметры берём
    с самого большого знакомого окна: ступень выше 160k обязана стартовать от конфигурации 160k,
    а не от 64k.
    """
    spec = FAMILIES[fam]
    src = ENGINE.parent / "harness" / "config" / f"{spec['base']}.json"
    cfg = json.loads(src.read_text(encoding="utf-8"))
    base_win = win if win in CTX else max(CTX, key=CTX.get)
    args = [a for a in cfg["args"]]
    # Флаги прежней точки, которые прогон 16.11 не наследует: берём окно из таблицы.
    args = set_value(args, "--max-context", str(ctx_of(win)))
    args = set_value(args, "--prefill", PREFILL)
    args = set_value(args, "--native", str(spec["model"]))
    args = set_value(args, "--att-mb", str(att or (spec["att"][base_win] if isinstance(spec["att"], dict)
                                                   else spec["att"])))
    args = set_value(args, "--vram-reserve-mib", str(reserve or spec["res"][base_win]))
    args = set_value(args, "--mtp", "0")           # MTP в сетке окон выключен: только чистый greedy
    args = set_value(args, "--kv-type", "q4_0")
    args = set_value(args, "--chunk", "128")
    args = set_value(args, "--batch", "1")
    if "--no-graph" not in args:
        args.append("--no-graph")
    # FA-layer: «all» - намерение 11.11, но с 18.11 его начали уважать новые exe, а пин
    # sync1622 читает env молча: одна и та же argv давала cuBLAS против FA по всем слоям
    # (tg -40 %). Значение переопределяется окружением, "" или "default" = не передавать.
    fa_layer = os.environ.get("STRATA_Q36_FA_LAYER", "all")
    env = {"STRATA_Q36_SUPER_CHUNK": str(super_n or spec["super"])}
    if fa_layer not in ("", "default"):
        env["STRATA_Q36_FA_LAYER"] = fa_layer
    cfg.update({
        "exe": str(STRATA_EXE),
        "cwd": str(ENGINE),
        "lib_dirs": [str(STRATA_BUILD), str(CUDA_BIN)],
        "log": str(SESSION / f"grid16-{fam}-{win}{suffix}-strata.log"),
        "model_name": f"grid16-{fam}-{win}",
        "port": port_of(fam, win, "strata"),
        "lazy_load": True,
        "min_free_vram_mib": 6000,
        "before_load": ('powershell -NoProfile -ExecutionPolicy Bypass -File '
                        f'"C:\\Projects\\Strata-3060Ti\\harness\\scripts\\gate_ram.ps1" {spec["gate"]}'),
        "before_load_strict": True,
        "before_load_timeout_s": 30,
        "env": env,
    })
    if spec["pack"]:
        cfg["tokenizer"] = str(spec["pack"])
    else:
        cfg.pop("tokenizer", None)
    cfg["args"] = args
    return cfg


TEMPLATE_NAME = "chat_template.jinja"


def pack_tokenizer_src() -> pathlib.Path:
    """Первый пак Qwen36 с готовым vocab-файлом - донор общей (не шаблонной) части токенизатора."""
    return next(p for p in sorted(PACKS.glob("*/tokenizer")) if (p / "vocab.json").is_file())


def sha1(path: pathlib.Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()[:12]


def tokenizer_diff(tok: pathlib.Path, src: pathlib.Path) -> list[str]:
    """Расхождения собранного каталога с паком-донором: пусто - значит каталог полный.

    serve читает из каталога не только vocab.json: на server.py:10163-10172 идут ещё
    merges.txt, token_type.json и tokenizer.json. 16.11 копия ограничивалась тремя именами,
    token_type.json отсутствовал, и все пять Страта-точек huihui-q5km отдали rc=1 с
    FileNotFoundError на этой строке - мерка по наличию «своих» трёх файлов этого не видела.
    Шаблон в расхождениях не сверяется: он по замыслу собственный, из gguf, и равенство с
    донорским шаблоном не было бы дефектом (для huihui он как раз обязан отличаться).
    """
    want = {p.name for p in src.iterdir() if p.is_file() and p.name != TEMPLATE_NAME}
    have = {p.name for p in tok.iterdir() if p.is_file()}
    out = [f"не скопировано из пака: {n}" for n in sorted(want - have)]
    out += [f"лишний файл в каталоге: {n}" for n in sorted(have - want - {TEMPLATE_NAME})]
    out += [f"расхождение байтов с паком: {n}" for n in sorted(want & have)
            if sha1(tok / n) != sha1(src / n)]
    if TEMPLATE_NAME not in have:
        out.append(f"нет собственного шаблона: {TEMPLATE_NAME}")
    return out


def ensure_tokenizer(fam: str) -> pathlib.Path:
    """Каталог токенизатора для модели без готового пака: весь набор донора + родной шаблон gguf.

    serve.server берёт chat_template.jinja из каталога токенизатора (server.py:10295) и не
    смотрит в gguf, а без поля `tokenizer` падает на несуществующем engine/pack/full:
    точка huihui-q5km 64k отдала rc=1 с «the model's tokenizer is missing» (мера 16.11).
    Не-шаблонные файлы во всех паках Qwen36 байтово идентичны (vocab dfc1df528684,
    merges 071920807d53, tokenizer.json 3b560c34ca73, token_type 47af6cf21427 - сверка
    хешей 16.11 по четырём пакам), поэтому их берут у любого пака - но все до единого,
    и copying-список собирается из фактического содержимого донора, а не из константы:
    константа и есть причина, по которой token_type.json не доехал до стенда.
    Шаблон кладётся собственный из gguf, иначе промпт размечался бы чужой разметкой.
    """
    spec = FAMILIES[fam]
    src = pack_tokenizer_src()
    tok = PROF_DIR / f"{fam}-tokenizer"
    tok.mkdir(parents=True, exist_ok=True)
    for f in sorted(src.iterdir()):
        if not f.is_file() or f.name == TEMPLATE_NAME:
            continue
        dst = tok / f.name
        if not dst.is_file() or sha1(dst) != sha1(f):
            dst.write_bytes(f.read_bytes())
    # Layout 0.2.16: gguf_reader переехал в engine/terminal/tools (в engine/tools остались
        # только BENCH.bat и bench/), поэтому прежний путь давал ModuleNotFoundError в selftest.
        sys.path.insert(0, str(ENGINE / "terminal" / "tools"))
    from gguf_reader import GGUFFile
    # gguf_reader разбирает только заголовок и метаданные (tensor data не читается), поэтому
    # родной шаблон сверяется с gguf на каждой сборке, а не «один раз за жизнь каталога»:
    # оставленный от прежней сборки чужой chat_template.jinja иначе молча размечал бы промпт.
    text = GGUFFile(spec["model"]).metadata.get("tokenizer.chat_template")
    if not isinstance(text, str) or not text:
        raise ValueError(f"в {spec['model'].name} нет tokenizer.chat_template - шаблон взять неоткуда")
    tpl = tok / TEMPLATE_NAME
    # Побайтно, а не write_text: в текстовом режиме Windows переводит \n в \r\n, и шаблон
    # перестает быть равным байтам из gguf (16.11: 8214 байта на диске против 8057 в модели,
    # расхождение ровно на число строк). read_text в контроле этой разницы не видел.
    if not tpl.is_file() or tpl.read_bytes() != text.encode():
        tpl.write_bytes(text.encode())
    bad = tokenizer_diff(tok, src)
    if bad:
        raise ValueError("каталог токенизатора не полный: " + "; ".join(bad))
    return tok


def write_profile(fam: str, win: str, att: str = "", super_n: str = "", reserve: str = "",
                  suffix: str = "") -> pathlib.Path:
    PROF_DIR.mkdir(parents=True, exist_ok=True)
    cfg = make_profile(fam, win, att, super_n, reserve, suffix)
    if "tokenizer" not in cfg:
        cfg["tokenizer"] = str(ensure_tokenizer(fam))
    p = PROF_DIR / f"grid16-{fam}-{win}{suffix}.json"
    p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def log_markers(path: pathlib.Path, start: int) -> list[str]:
    if not path.exists():
        return ["(лога движка нет)"]
    text = path.read_text(encoding="utf-8", errors="replace")[start:]
    return [l.strip() for l in text.splitlines() if any(m in l for m in MARKERS)]


def knob_report(path: pathlib.Path, start: int) -> dict[str, str]:
    """Эффективные env-рычаги из баннеров движка («knob --fa = -2 from env»).

    С 18.11 новые exe читают STRATA_Q36_*, а exe sync1622 - молча игнорирует, и носитель
    это скрыл: сетка 16.11 физически снята на cuBLAS, а head-серия 18.11 - на FA по всем
    слоям при той же argv (tg -40 %). Баннер движка - единственный первичник того, что
    реально применилось; у старого exe строк нет, и пустой словарь надо читать как
    «рычаг не применён», а не как «значение из намерения носителя».
    """
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8", errors="replace")[start:]
    return {flag: f"{value} ({src})" for flag, value, src
            in re.findall(r"knob (--\S+) = (\S+) from (\S+)", text)}


def kill_tree(pid: int) -> None:
    """Снимает всё дерево: serve.server ноги Страты - отдельный процесс, terminate() child-а
    его не видит, и занятый порт отравил бы следующую точку (тот же дефект мерил на зонде 5080)."""
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True,
                   encoding="utf-8", errors="replace", timeout=60)


def run_strata(fam: str, win: str, profile: pathlib.Path, fuse_s: float = 0.0,
               chars: int | None = None) -> dict:
    cfg = json.loads(profile.read_text(encoding="utf-8"))
    # Окно берём из самого профиля, а не из таблицы: подбор и лесенка пишут профиль с
    # перебитым --max-context, и CTX[win] дал бы в запись чужое число токенов.
    port = int(cfg["port"])
    ctx = int(value_of(cfg["args"], "--max-context") or ctx_of(win))
    chars = chars_of(win) if chars is None else int(chars)
    engine_log = pathlib.Path(cfg["log"])
    log_start = engine_log.stat().st_size if engine_log.exists() else 0
    cmd = [str(VENV_PY), str(LIVE), str(profile), PREFILL, str(chars), str(port)]
    # Дочерний python пишет stdout в кодировке локали (для ru-хоста cp1251), а разбираем мы
    # её как utf-8 - служебные строки вида «vram gate … занято» приходили мусором.
    env = {**os.environ, **cfg.get("env", {}), "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    rec = {"leg": "strata", "family": fam, "window": win, "ctx": ctx, "chars": chars,
           "port": port, "super": cfg["env"]["STRATA_Q36_SUPER_CHUNK"],
           "att_mb": value_of(cfg["args"], "--att-mb"),
           "reserve_mib": value_of(cfg["args"], "--vram-reserve-mib"),
           # Носитель модели пишется в каждую запись: с 16.11 heretic-q4km читается с HDD, и
           # без пути в записи свод не отличил бы «число снято с G:» от «число снято с D:».
           "model_path": value_of(cfg["args"], "--native"),
           "engine": None, "markers": log_markers(engine_log, log_start),
           # Эффективные env-рычаги по баннеру движка: без этого поля запись не отличает
           # cuBLAS у старого exe от FA у нового при одинаковой argv.
           "knobs": knob_report(engine_log, log_start)}
    t0 = time.time()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace", cwd=str(ENGINE), env=env)
    try:
        out, err = proc.communicate(timeout=fuse_s if fuse_s > 0 else None)
        rec["rc"] = proc.returncode
    except subprocess.TimeoutExpired:
        kill_tree(proc.pid)
        out, err = proc.communicate()
        rec.update({"rc": 2, "seconds": round(time.time() - t0, 1),
                    "error": (f"предохранитель: точка идёт дольше {fuse_s / 60:.0f} мин "
                              "(время вместе с загрузкой модели) - дерево процессов снято taskkill, "
                              "мера не состоялась"),
                    "stderr_tail": (err or "").splitlines()[-3:]})
        return rec
    rec["seconds"] = round(time.time() - t0, 1)
    for line in (out or "").splitlines():
        s = line.strip()
        if s.startswith("{"):
            try:
                rec["point"] = json.loads(s)
            except json.JSONDecodeError:
                rec["point_raw"] = s
        elif s.startswith("engine:"):
            m = PP_TG.search(s)
            rec["engine"] = s[len("engine:"):].strip()
            if m:
                rec["pp"] = float(m.group(2))
                rec["tg"] = float(m.group(5))
                rec["prefill_ms"] = int(m.group(1))
                rec["gen_ms"] = int(m.group(4))
        elif s:
            rec.setdefault("note", []).append(s)
    if rec["rc"] != 0:
        rec["stderr_tail"] = (err or "").splitlines()[-3:]
    used = ((rec.get("point") or {}).get("usage") or {}).get("prompt_tokens")
    if isinstance(used, int) and ctx:
        # Заполнение окна: pp ступени лесенки имеет смысл как скорость НА ПОЛНОМ окне.
        # Единицы промпта (430 080 знаков) на это не хватает - значит точка мерит не то окно.
        rec["fill"] = round(used / ctx, 3)
        rec["master_len"] = master_len()
    return rec


def http_json(url: str, body: dict | None, timeout: int) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def llama_measures(text: str) -> dict:
    """pp/tg llama-ноги из лога. Берётся ПОСЛЕДНЯя сводка: за точку отправляется один запрос,
    но при повторном прогоне в тот же лог сводок несколько, и прежняя была бы чужой."""
    out: dict = {}
    pp, tg = LLAMA_PP.findall(text), LLAMA_TG.findall(text)
    if pp:
        out["prefill_ms"] = float(pp[-1][0])
        out["prompt_tokens"] = int(pp[-1][1])
        out["pp"] = float(pp[-1][3])
    if tg:
        out["gen_ms"] = float(tg[-1][0])
        out["gen_tokens"] = int(tg[-1][1])
        out["tg"] = float(tg[-1][3])
    out["pp_lines"], out["tg_lines"] = len(pp), len(tg)
    return out


def llama_point(fam: str, win: str) -> tuple[str, str, str]:
    """(ncmoe, ub, источник) для ноги llama. Окна вне рамки берут строку самого большого
    знакомого окна: лесенка меряется Стратой, а подбор llama идёт на 160k."""
    table = FAMILIES[fam]["llama"]
    return table[win] if win in table else table[max(table, key=lambda w: CTX[w])]


def run_llama(fam: str, win: str, fuse_s: float = 0.0, ncmoe: str = "", suffix: str = "") -> dict:
    spec = FAMILIES[fam]
    base_ncmoe, ub, src = llama_point(fam, win)
    ncmoe = ncmoe or base_ncmoe
    ctx, port, chars = ctx_of(win), port_of(fam, win, "llama"), chars_of(win)
    exe = LLAMA_BIN / "llama-server.exe"
    log = SESSION / f"grid16-{fam}-{win}{suffix}-llama.log"
    args = [str(exe), "-m", str(spec["model"]), "-c", str(ctx), "--n-cpu-moe", ncmoe, "-ngl", "99",
            "-ctk", "q4_0", "-ctv", "q4_0", "-fa", "on", "-ub", ub, "-b", "2048",
            "--load-mode", "none", "--jinja", "--host", "127.0.0.1", "--port", str(port),
            "-t", "6", "-tb", "8", "--alias", f"grid16-{fam}-{win}"]
    prompt = MASTER.read_text(encoding="utf-8", errors="replace")[:chars]
    rec = {"leg": "llama", "family": fam, "window": win, "ctx": ctx, "chars": chars, "port": port,
           "ncmoe": ncmoe, "ncmoe_src": "подбор" if ncmoe != base_ncmoe else src, "ub": ub,
           "model_path": str(spec["model"]), "rc": None}
    with log.open("w", encoding="utf-8", errors="replace") as fh:
        t_all = time.time()
        proc = subprocess.Popen(args, cwd=str(LLAMA_BIN), stdout=fh, stderr=subprocess.STDOUT,
                                env={**os.environ, "PATH": f"{CUDA_BIN};{os.environ['PATH']}"})
        try:
            ready = False
            for _ in range(450):                      # 25 ГиБ с HDD-кэша - до 15 мин
                if proc.poll() is not None:
                    rec["rc"] = 1
                    rec["error"] = f"llama-server вышел кодом {hex(proc.returncode & 0xffffffff)} до готовности"
                    return rec
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/props", timeout=2) as r:
                        if r.status == 200:
                            ready = True
                            break
                except Exception:
                    pass
                time.sleep(2)
            if not ready:
                rec["rc"] = 1
                rec["error"] = "/props не дождался (15 мин)"
                return rec
            # Годность ступени лесенки мерится по ГОРЯЧЕМУ прогону, поэтому загрузка модели
            # зафиксирована отдельным полем и в предохранитель не входит.
            rec["load_seconds"] = round(time.time() - t_all, 1)
            body = {"messages": [{"role": "user", "content": prompt}], "max_tokens": 256,
                    "temperature": 0}
            t0 = time.time()
            try:
                resp = http_json(f"http://127.0.0.1:{port}/v1/chat/completions", body,
                                 fuse_s if fuse_s > 0 else 3600)
            except (TimeoutError, urllib.error.URLError) as exc:
                rec["rc"] = 2
                rec["seconds"] = round(time.time() - t0, 1)
                why = (f"предохранитель: ответ не пришёл за {fuse_s / 60:.0f} мин (без загрузки)"
                       if "timed out" in str(exc).lower() else f"запрос оборвался: {exc}")
                rec["error"] = f"{why} - {type(exc).__name__}, мера не состоялась"
                return rec
            rec["seconds"] = round(time.time() - t0, 1)
            rec["usage"] = resp.get("usage")
            rec["finish"] = resp.get("choices", [{}])[0].get("finish_reason")
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
    text = log.read_text(encoding="utf-8", errors="replace")
    meas = llama_measures(text)
    rec.update({k: v for k, v in meas.items() if not k.endswith("_lines")})
    used = (rec.get("usage") or {}).get("prompt_tokens")
    if isinstance(used, int) and ctx:
        rec["fill"] = round(used / ctx, 3)
    ok = "pp" in meas and "tg" in meas
    if ok:
        # Сверка с usage ответа: сводка обязана относиться к этому же запросу.
        used = (rec.get("usage") or {}).get("prompt_tokens")
        if isinstance(used, int) and meas["prompt_tokens"]:
            rec["tokens_match"] = abs(used - meas["prompt_tokens"]) <= 64
            if not rec["tokens_match"]:
                rec["note"] = (f"сводка лога говорит о {meas['prompt_tokens']} токенах, "
                               f"ответ - о {used}: сводка взята не из этого запроса")
    rec["rc"] = 0 if ok else 2
    if not ok:
        # Сервер ответил и сессию довёл - значит точка живая, а меры нет: это «проверка
        # не состоялась» (rc=2), а не падение движка (rc=1).
        rec["error"] = ("в логе нет полной сводки prompt eval time / eval time "
                       f"(сводок pp: {meas.get('pp_lines', 0)}, tg: {meas.get('tg_lines', 0)}) "
                       "- pp/tg не измерены")
    return rec


def wait_ram(gate_gib: float, timeout_s: int = 300, probe_s: int = 10) -> tuple[float, int]:
    """Ждём возврата свободной RAM до гейта семейства; возвращаем (замер, сколько ждали).

    Мгновенный снимок сразу после точки непригоден: память предыдущего движка
    освобождается не в тот же миллисекундный тик, и здоровая точка получилась бы
    «отклонённой» по гейту (проверено 16.11 на четырёх подряд отказавших семействах).
    """
    waited = 0
    while True:
        avail = free_ram_gib()
        if avail >= gate_gib or waited >= timeout_s:
            return avail, waited
        time.sleep(probe_s)
        waited += probe_s


TOOLCHAIN_IMAGES = ("nvcc.exe", "cicc.exe", "ptxas.exe", "cl.exe", "cmake.exe", "ninja.exe", "link.exe")


def parse_toolchain(text: str) -> list[str]:
    """`tasklist /FO CSV /NH` -> живые компиляторщики со счётчиком; заголовок и мусор отбрасываются."""
    seen: dict[str, int] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith('"'):
            continue
        first = line.split('","')[0].lstrip('"')
        if first in TOOLCHAIN_IMAGES:
            seen[first] = seen.get(first, 0) + 1
    return [f"{k} x{v}" for k, v in sorted(seen.items())]


def toolchain_live() -> list[str]:
    try:
        raw = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return ["tasklist не ответил"]
    return parse_toolchain(raw.stdout.decode("cp866", "replace"))


def wait_toolchain(timeout_s: int = 2400, probe_s: int = 30) -> tuple[list[str], int]:
    """Ждём окончания сборки, а не снимаем точку под ней.

    Грязные окна 16.11 (14:40-15:13) стоили четырёх клеток heretic-q4km 160k: -4,0 % pp.
    Отказ без ожидания сжёг бы всю серию в rc=2, поэтому ждём, как wait_ram ждёт память.
    """
    waited = 0
    while True:
        busy = toolchain_live()
        if not busy or waited >= timeout_s:
            return busy, waited
        time.sleep(probe_s)
        waited += probe_s


def model_carrier_ok(path: pathlib.Path) -> tuple[bool, str]:
    """Приказ 19.11: модели для прогона брать только с D: (SSD).

    Проверка идёт по БУКВЕ ТОМА, а не по типу носителя: `bench_dialog` уже отказывает по
    `media=HDD`/`UNKNOWN`, но тип не отличает D: SSD от C: SSD, где рабочих копий нет и где
    системный диск дал бы совсем другой профиль кеша. Отказ поднимается до старта сервера -
    тратьть окно GPU на точку, которую потом нельзя внести в свод, незачем.
    """
    vol = (str(path.drive).rstrip(":\\").upper() or "?")
    if vol not in MODEL_VOLUMES:
        return False, (f"модель на томе {vol}: ({path}) - прогон разрешён только с "
                       + "/".join(f"{v}:" for v in MODEL_VOLUMES) + " SSD")
    return True, ""


def wait_gpu_free(port: int, timeout_s: int = 3600, probe_s: int = 30) -> tuple[bool, int | None, int]:
    """Ждём, пока предыдущая точка освободит порт и VRAM; возвращаем (порт свободен, MiB, сколько ждали).

    Мгновенная проверка здесь непригодна так же, как для RAM: у длинной клетки 160k без MMQ
    остаток движка держал порт и карту 46 минут после того, как носитель точки уже умер
    (проверено 19.11 на grid16-pin-mq16-2 / grid16-new-mq16-2 - обе отклонились за 2 секунды).
    Порт и VRAM ждём одним циклом: освобождаются они вместе, когда доживает предыдущий прогон.
    """
    waited = 0
    while True:
        free = port_free(port)
        used = vram_used_mib()
        if free and (used is None or used <= GPU_GATE_MIB):
            return True, used, waited
        if waited >= timeout_s:
            return free, used, waited
        time.sleep(probe_s)
        waited += probe_s


def preflight_point(fam: str, win: str, leg: str) -> str | None:
    spec = FAMILIES[fam]
    if not spec["model"].is_file():
        return f"нет модели {spec['model']}"
    ok, why = model_carrier_ok(spec["model"])
    if not ok:
        return why
    if leg == "strata" and not STRATA_EXE.is_file():
        return f"нет движка {STRATA_EXE}"
    if leg == "llama" and not (LLAMA_BIN / "llama-server.exe").is_file():
        return f"нет {LLAMA_BIN / 'llama-server.exe'}"
    if not MASTER.is_file():
        return f"нет промпта {MASTER}"
    port = port_of(fam, win, leg)
    free, used, waited = wait_gpu_free(port)
    if not free:
        return (f"порт {port} занят (остаток процесса от прежней точки) - не освободился за {waited} с")
    if used is None:
        return "nvidia-smi не ответил - занятость VRAM не измерена"
    if used > GPU_GATE_MIB:
        return f"карта занята чужим процессом ({used} MiB > {GPU_GATE_MIB})"
    busy, waited = wait_toolchain()
    if busy:
        return (f"идёт сборка ({', '.join(busy)}) - не закончилась за {waited} с; "
                "точка под компилятором была бы грязной")
    avail, waited = wait_ram(spec["gate"])
    if avail < spec["gate"]:
        return (f"RAM {avail:.1f} ГиБ свободно, гейт семейства {spec['gate']} ГиБ "
                f"- не вернулась за {waited} с после прежней точки")
    return None


def stops_series(rc: int, keep_going: bool) -> bool:
    """Серию обрывает только падение движка (rc=1); отказ по гейту (rc=2) - вердикт точки."""
    return rc == 1 and not keep_going


def run_series(a: argparse.Namespace) -> int:
    fams = [f.strip() for f in a.families.split(",") if f.strip()]
    unknown = [f for f in fams if f not in FAMILIES]
    if unknown:
        print(f"[FAIL] неизвестных семейств: {unknown}; известные: {sorted(FAMILIES)}")
        return 2
    wins = [w.strip() for w in a.windows.split(",") if w.strip()] or WINDOWS
    legs = [l.strip() for l in a.legs.split(",") if l.strip()]
    reps, fuse_s = max(1, int(a.reps)), float(a.max_minutes) * 60.0
    out = SESSION / f"grid16-{dt.date.today():%Y-%m-%d}.jsonl"
    SESSION.mkdir(parents=True, exist_ok=True)
    rc_all = 0
    # Снимок покрытия на старт прогона: `--skip-covered` обязан отвечать на «что уже снято ДО
    # меня», а не на «что я сам дописал секундой ранее». Дни все, сборка текущая - иначе
    # полночь обнуляет покрытие, а мера без штампа закрывает клетку чужого движка.
    prev = covered_snapshot() if a.skip_covered else []
    with out.open("a", encoding="utf-8") as fh:
        for fam in fams:
            for leg in legs:
                for win in wins:
                    have = cell_measures(prev, fam, win, leg) if a.skip_covered else 0
                    if have >= reps and a.skip_covered:
                        print(f"[SKIP] {leg} {fam} {win}: клетка уже закрыта - мерок {have} "
                              f"из {reps}, пересъём запрещён планом", flush=True)
                        continue
                    if have:
                        print(f"[TOPUP] {leg} {fam} {win}: в артефакте {have} чистых мерок "
                              f"из {reps} - снимаю недостающие {reps - have}", flush=True)
                    for rep in range(have + 1, reps + 1):
                        stop = preflight_point(fam, win, leg)
                        if stop:
                            # Отказ по гейту - это вердикт точки (RAM/VRAM/порт), а не поломка
                            # прогона: запись в артефакт и продолжение. Повторять её нет смысла -
                            # гейт за секунды не откроется, а потеряны будут все остальные окна.
                            emit(fh, {"leg": leg, "family": fam, "window": win, "rc": 2,
                                      "error": stop}, a.tag, rep if reps > 1 else 0)
                            rc_all = max(rc_all, 2)
                            break
                        which = f" rep={rep}/{reps}" if reps > 1 else ""
                        if leg == "strata":
                            prof = write_profile(fam, win)
                            print(f"=== strata {fam} {win} port={port_of(fam, win, 'strata')} "
                                  f"chars={chars_of(win)}{which} ===", flush=True)
                            rec = run_strata(fam, win, prof, fuse_s)
                        else:
                            print(f"=== llama {fam} {win} port={port_of(fam, win, 'llama')} "
                                  f"chars={chars_of(win)} ncmoe={llama_point(fam, win)[0]}"
                                  f"{which} ===", flush=True)
                            rec = run_llama(fam, win, fuse_s)
                        # Штамп сборки нужен и рамке: ветка подбора и лесенки идёт через emit,
                        # а рамка писала в файл сама - точки нового движка ложились без поля
                        # build, покрытие видело нули, и лесенка не находила базу рамки.
                        emit(fh, rec, a.tag, rep if reps > 1 else 0)
                        if stops_series(int(rec.get("rc") or 0), a.keep_going):
                            # Движок отказался грузиться или упал - системный сбой, следующая точка
                            # на том же GPU только добавит шума.
                            print(f"[STOP] rc=1 на {fam} {leg} {win}: артефакт {out}", flush=True)
                            return 1
                        if rec.get("rc"):
                            rc_all = max(rc_all, int(rec["rc"]))
    print(f"серия завершена, артефакт: {out}")
    return rc_all


MIN_PP, MIN_TG, MAX_HOT_S, LOAD_ALLOW_S = 200.0, 10.0, 900.0, 900.0
# Годность ступени по заполнению: ДОЛЖНА быть относительной к базовой ступени той же серии.
# Абсолютный 0.95 краснил законные точки (замер 16.11: fill 0.945 на 80k и 0.881 на 96k при
# полном промпте - плотности CHARS/CTX в рамке разные, 2.64-2.90, а знаков на токен ~3.0),
# а нижний санитарный порог ловит настоящий случай - промпт обрезался до длины меньшей ступени.
FILL_TOL, FILL_ABS_MIN = 0.97, 0.80
# Тот же класс дефекта, что и с заполнением, но по скорости: пороги ступени обязаны
# сниматься с меры рамки (доля REL_FRACTION), а не с постоянных pp>=200/tg>=10.
REL_FRACTION = 0.5
# Годность точки llama-ноги как СКОРОСТИ модели: не ниже этой доли pp Страты той же клетки.
# Здоровый коридор llama/strata по замеру 16.11 - 0,68-0,90, а вытеснение страниц даёт
# 0,07-0,31 (heretic-q5km 160k 56/851, huihui-q5km 96k 72/1052, kat-iq4xs 64k 418/1352):
# резать можно где угодно между 0,35 и 0,68, правило стоит на круглом 0,5 - вдвое от
# нижнего здорового значения и вдвое от верхнего больного.
LLAMA_RATIO_MIN = 0.5
# Метки, образующие рамку: это точки клетки «семейство × нога × окно», снятые с табличными
# осями. Подбор (tune) и лесенка (ladder) идут по другим осям/окнам, код (code, code-probe) -
# вообще в другой журнал, поэтому в базу сравнения не входят. `retry-llama` здесь обязана быть:
# это добор клетки рамки llama-ногой, и без неё чистая мера 15:28 (kat-q5km llama 64k, pp 684,86)
# осталась бы невидимой - сводка показала бы ложный пробел и повлекла пересъёмку на 40 мин GPU.
GRID_TAGS = ("", "repeat", "retry-tokfix", "retry-llama")
# Грязные окна съёмки: интервалы, внутри которых шла полная компиляция (nvcc/cl -j 4 + ninja,
# запись на F:) и двигала pp/tg. Основание - признание соседнего сеанса 12:12Z и подтверждение
# пользователя «да, с 14:40». Цена меры на законной паре осей 256|8, окно 160k, та же сборка:
# чистый снимок 916,8 pp / 14,3 tg (14:35:53) против 879,8 / 9,6 (15:04:05) -
# минус 37,0 pp (-4,0 %) и минус 4,7 tg. Такие записи не идут ни в сводку, ни в базу
# сравнения ступени: иначе лесенка сравнивала бы себя с грязной мерой (замер 16.11 15:04 -
# базовая ступень унаследовала бы 879,8/9,2 как эталон).
DIRTY_SLOTS = [(dt.datetime(2026, 11, 16, 14, 40), dt.datetime(2026, 11, 16, 15, 13))]
# Файл дополняемых окон, по одному на строку: «2026-11-16T14:40:00..2026-11-16T15:13:00»,
# «#» - комментарий. Основание: окно компиляции закрывается по ФАКТУ (старт и финиш объявляет
# соседний сеанс), а править DIRTY_SLOTS на каждый цикл сборки - значит менять носитель в тот
# момент, когда он уже пишет артефакт. Рядом лежит и вторая причина: у прежних записей окно
# 14:40-15:13 уже сожжено, а у нового цикла будут свои границы.
# Файл читается лениво (по mtime и размеру), чтобы смена окна между стадиями прогона не
# требовала перезапуска, а отсутствующий файл не менял поведение (тогда только DIRTY_SLOTS).
BUILD_WINDOWS_FILE = pathlib.Path(r"E:\tmp\grid16\build-windows.txt")
_windows_cache: tuple[pathlib.Path, float, list] | None = None


def parse_window(line: str) -> tuple[dt.datetime, dt.datetime] | None:
    """Одно окно из строки файла; None - пусто, комментарий, битый формат или начало >= конца."""
    text = line.split("#", 1)[0].strip()
    if not text:
        return None
    parts = [p.strip() for p in text.split("..")]
    if len(parts) != 2:
        return None
    try:
        begin, end = dt.datetime.fromisoformat(parts[0]), dt.datetime.fromisoformat(parts[1])
    except ValueError:
        return None
    return (begin, end) if end > begin else None


def windows_in_file(path: pathlib.Path) -> list[tuple[dt.datetime, dt.datetime]]:
    """Базовое окно плюс разобранные строки УКАЗАННОГО файла - парсер один на все случаи.

    Отдельная функция нужна мерке закрытия окна: она обязана проверять дубль по тому же файлу,
    который пишет, а не по действующему пути носителя.
    """
    out = list(DIRTY_SLOTS)
    if path.is_file():
        for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
            w = parse_window(raw)
            if w and w not in out:
                out.append(w)
    return out


def build_windows() -> list[tuple[dt.datetime, dt.datetime]]:
    """Жёсткое базовое окно плюс строки файла окон - единый источник для is_dirty."""
    global _windows_cache
    path = BUILD_WINDOWS_FILE
    st = path.stat() if path.is_file() else None
    key = (path, st.st_mtime if st else 0.0, st.st_size if st else 0)
    if _windows_cache and _windows_cache[:3] == key:
        return _windows_cache[3]
    out = windows_in_file(path)
    _windows_cache = (path, key[1], key[2], out)
    return out


def windows_str() -> str:
    """Окна компиляции одной читаемой строкой - сводка обязана печатать то же, что исключает."""
    return ", ".join(f"{b:%H:%M}-{e:%H:%M}" for b, e in build_windows())


def rec_span(rec: dict) -> tuple[dt.datetime, dt.datetime] | None:
    """Интервал съёмки записи: stamp плюс длительность (нужен для пометки о пересечении)."""
    s = str(rec.get("stamp") or "")
    try:
        begin = dt.datetime.fromisoformat(s)
    except ValueError:
        return None
    secs = rec.get("seconds")
    end = begin + dt.timedelta(seconds=float(secs)) if isinstance(secs, (int, float)) else begin
    return begin, max(begin, end)


def is_dirty(rec: dict) -> bool:
    """Съёмка начата внутри объявленного грязного окна.

    Граница - по СТАРТУ, а не по пересечению интервала: это решение пользователя
    («да, с 14:40»). Пересечение по длительности отсекло бы и чистую базовую точку 14:35:53
    (мера dirty_since_2026-11-16: по старту грязных 4, по пересечению - 5), то есть
    сломало бы самое сравнение «грязь против чисти». Такие записи read_records помечает
    отдельно строкой «под сомнением», но из сводки не выбрасывает.
    Запись без stamp (синтетика контролей) грязной не считается.
    """
    span = rec_span(rec)
    if span is None:
        return False
    return any(begin <= span[0] < end for begin, end in build_windows())


def is_suspect(rec: dict) -> bool:
    """Начата до границы, но закончилась внутри грязного окна - физически мерилась под
    компилятором частично. Пометка, а не отсев: пользователь выбрал границу по старту."""
    span = rec_span(rec)
    if span is None or is_dirty(rec):
        return False
    return any(span[0] < begin <= span[1] or span[0] < end <= span[1]
               for begin, end in build_windows())


def artifact_path(day: dt.date | None = None) -> pathlib.Path:
    """Файл мер съёмочного дня (append-only) - одна точка правды для сводки и порогов."""
    return SESSION / f"grid16-{(day or dt.date.today()):%Y-%m-%d}.jsonl"


def parse_combo(text: str) -> tuple[str, str, str]:
    """Комбинация подбора Страты: «att|super», контрольная - «att|super|reserve».

    Решётка из плана (256|4, 512|4, 128|4, 256|8, 256|1) - две оси; третье поле добавлено,
    чтобы контроль --vram-reserve-mib не требовал второго флага и второй ветки в прогоне.
    """
    parts = [p.strip() for p in str(text).split("|")]
    if len(parts) not in (2, 3) or not parts[0].isdigit() or not parts[1].isdigit():
        raise ValueError(f"комбинация {text!r}: ждали «att|super» из цифр, например 512|4")
    if len(parts) == 3 and not parts[2].isdigit():
        raise ValueError(f"комбинация {text!r}: reserve обязано быть числом МиБ")
    return parts[0], parts[1], parts[2] if len(parts) == 3 else ""


def hot_seconds(rec: dict) -> float | None:
    """Горячее время точки по сводке движка (prefill + gen) - БЕЗ загрузки модели с диска."""
    if rec.get("prefill_ms") is None or rec.get("gen_ms") is None:
        return None
    return round((float(rec["prefill_ms"]) + float(rec["gen_ms"])) / 1000.0, 1)


def median_of(recs: list[dict], get) -> float | None:
    vals = [float(get(r)) for r in recs if get(r) is not None]
    return round(statistics.median(vals), 1) if vals else None


def step_verdict(pp: float | None, tg: float | None, hot: float | None,
                 min_pp: float = MIN_PP, min_tg: float = MIN_TG,
                 max_hot: float = MAX_HOT_S) -> tuple[bool, str]:
    """Годность ступени: pp/tg по сводке движка, время - горячее.

    Порог 15 мин пользователь зафиксировал для ГОРЯЧЕГО прогона («пока не станет минут,
    скажем, 15 на прогон, горячий, не учитывая время загрузки моделей»), поэтому мерит
    prefill+gen, а не wall-clock: загрузка 18 ГиБ с диска сама по себе минуты и к годности
    окна отношения не имеет.
    """
    if pp is None or tg is None:
        return False, "pp/tg не измерены (нет сводки движка)"
    if hot is None:
        return False, "горячее время не измерено (нет сводки prefill/gen)"
    if pp < min_pp:
        return False, f"pp {pp:.1f} < {min_pp:.0f}"
    if tg < min_tg:
        return False, f"tg {tg:.1f} < {min_tg:.0f}"
    if hot > max_hot:
        return False, f"горячая точка {hot:.0f} с > {max_hot:.0f} с ({max_hot / 60:.0f} мин)"
    return True, f"pp {pp:.1f}, tg {tg:.1f}, горячая {hot:.0f} с"


def rung_floors(base_pp: float, base_tg: float, min_pp: float = MIN_PP,
                frac: float = REL_FRACTION) -> tuple[float, float]:
    """Пороги годности ступени: половина меры рамки и санитарное `pp >= MIN_PP`.

    Постоянный `tg >= 10` откалиброван по заполнению рамки (0,85), а лесенка меряет плотнее
    (0,953): на одной паре осей 256|8 heretic-q4km дала tg 13,9 точкой подборки и 9,2 базовой
    ступенью лесенки - серия встала на базе, хотя окно годное (замер 16.11, 15:04). План же
    формулирует годность относительно: «pp не ниже половины от 160k», то есть порог снимается
    с меры рамки, а не с постоянной.
    """
    return (max(min_pp, round(base_pp * frac, 1)), round(base_tg * frac, 1))


def build_of(rec: dict) -> str:
    return str(rec.get("build") or "")


def build_tag(leg: str) -> str:
    """Имя сборки ноги для поля `build`. Берётся ОТ ПУТИ EXE, а не от переменной каталога:
    `STRATA_EXE` вычисляется при импорте, и правка одного `STRATA_BUILD` нарисовала бы в записи
    сборку, которой не мерили (тот же дефект, который правка и закрывает)."""
    return LLAMA_BIN.parent.name if leg == "llama" else STRATA_EXE.parent.name


def set_strata_build(path) -> None:
    """Смена сборки Страты вживую: обязательна для обоих имён, иначе штамп разойдётся с exe."""
    global STRATA_BUILD, STRATA_EXE
    STRATA_BUILD = pathlib.Path(path)
    STRATA_EXE = STRATA_BUILD / "strata-q36.exe"


def keep_current_build(rows: list[dict]) -> list[dict]:
    """Точки одной клетки, снятые на сборке последней меры.

    Перепиннинг на другой движок в середине вечера (пользователь допускает выбор по
    контрольному замеру «старый против нового») иначе смешивает в одной медиане числа двух
    сборок - ровно тот класс, из-за которого вводились грязные окна. rows идут в порядке
    записи файла (артефакт append-only), поэтому последняя названная сборка и есть текущая.
    Записи без поля `build` - вся сетка, снятая до этой правки, - считаются одной сборкой,
    то есть прежнее поведение не меняется.
    """
    named = [build_of(r) for r in rows if build_of(r)]
    if not named:
        return rows
    current = named[-1]
    return [r for r in rows if build_of(r) == current]


def llama_sane_rows(rows: list[dict], ref: list[dict], fam: str, win: str) -> list[dict]:
    """Точки llama-ноги, годные как СКОРОСТЬ модели (отсев вытеснения страниц).

    Нога llama держит веса в RAM и гоняет MoE по CPU, поэтому при нехватке страниц вместо
    скорости получается диск: замер 16.11, свод 17:07 - heretic-q5km 160k дала 56 pp при
    851 pp Страты той же клетки (отношение 0,07), huihui-q5km 96k - 72 pp против 1052, а
    kat-iq4xs 64k - 418 против 1352. Все здоровые клетки llama/strata держатся в коридоре
    0,68-0,90 (heretic-q4km 0,72-0,79, kat-iq4xs 0,80-0,86), то есть между 0,5 и нижним
    здоровым значением есть зазор вдвое - правило обязано резать именно в нём.

    Без меры Страты той же клетки отсев не включается: сравнивать не с чем, а молча
    выбросить точку за неимением опоры - значит превратить закрытую клетку в пустую.
    """
    base = grid_medians(ref, fam, win, "strata")
    if not base or not base.get("pp"):
        return rows
    return [r for r in rows if not r.get("pp") or float(r["pp"]) >= LLAMA_RATIO_MIN * base["pp"]]


def grid_medians(recs: list[dict], fam: str, win: str, leg: str = "strata") -> dict | None:
    """Медиана точек самой рамки (без подбора и лесенки) по семейству, ноге и окну.
    Грязные снимки (окно компиляции) и точки чужой сборки в медиану не входят."""
    keep = [r for r in recs if str(r.get("family")) == fam and str(r.get("leg")) == leg
            and str(r.get("window")) == win and not r.get("rc")
            and not is_dirty(r) and (r.get("tag") or "") in GRID_TAGS]
    keep = keep_current_build(keep)
    if leg == "llama":
        keep = llama_sane_rows(keep, recs, fam, win)
    pp, tg = median_of(keep, lambda r: r.get("pp")), median_of(keep, lambda r: r.get("tg"))
    return None if pp is None or tg is None else {"pp": pp, "tg": tg, "n": len(keep)}


def cell_measures(recs: list[dict], fam: str, win: str, leg: str) -> int:
    """Сколько ЧИСТЫХ мерок самой рамки текущей сборки уже лежит в клетке.

    Это единственное, что нужно решению о съёме: клетка закрыта при `n >= reps`, а при
    `0 < n < reps` остаётся добрать `reps - n`, а не переснимать всё (пересъём закрытой
    клетки прямо запрещён планом, а точка llama-ноги на 128k стоит десятки минут GPU).
    Порог по `reps` нужен, чтобы переиспользование не съело заказанные повторы: сводка
    иначе молча получила бы однократную мерку вместо трёх.
    """
    med = grid_medians(recs, fam, win, leg)
    return 0 if med is None else int(med["n"])


def current_build_rows(rows: list[dict]) -> list[dict]:
    """Точки, снятые на ТЕКУЩЕЙ сборке своей ноги; без штампа - не покрытие.

    В отличие от keep_current_build здесь нельзя принимать записи без `build`: та мера
    считает их одной сборкой, когда названных в клетке нет, и клетка, снятая на прежнем
    движке, осталась бы без съёма на текущем (база лесёнки huihui-q5km 160k - этот случай).
    """
    return [r for r in rows
            if build_of(r) and build_of(r) == build_tag(str(r.get("leg") or "strata"))]


def all_days_records(root: pathlib.Path | None = None) -> list[dict]:
    """Записи ВСЕХ съёмочных дней: один сегодняшний файл слепнет на переходе через полночь.

    Очередь, стартовавшая 18.11, увидела бы пустой журнал и пересняла бы все клетки заново
    (часы GPU), а лесёнка без базы рамки не идёт вовсе. День не ось годности - ось одна:
    сборка, на которой мерили.
    """
    rows: list[dict] = []
    for p in sorted((root or GLM).glob("*_session/grid16-*.jsonl")):
        rows.extend(read_records(p))
    return rows


def covered_snapshot(root: pathlib.Path | None = None) -> list[dict]:
    """Снимок покрытия для --skip-covered: все дни, только точки текущей сборки ноги."""
    return current_build_rows(all_days_records(root))


def ladder_basis_medians(recs: list[dict], fam: str, win: str, chars: int) -> dict | None:
    """Медиана базовой ступени, уже снятой лесенкой при ТОЙ ЖЕ плотности промпта.

    Другая длина промпта - другое заполнение, а значит и другая база сравнения, поэтому
    совпадение chars обязательно.
    """
    keep = [r for r in recs if str(r.get("family")) == fam and str(r.get("leg")) == "strata"
            and str(r.get("window")) == win and str(r.get("tag") or "") == "ladder"
            and not r.get("rc") and not is_dirty(r)
            and int(((r.get("point") or {}).get("chars") or r.get("chars") or 0)) == int(chars)]
    keep = keep_current_build(keep)
    if not keep:
        return None
    med = {"pp": median_of(keep, lambda r: r.get("pp")),
           "tg": median_of(keep, lambda r: r.get("tg")),
           "hot_s": median_of(keep, hot_seconds),
           "fill": median_of(keep, lambda r: r.get("fill")), "n": len(keep)}
    return None if None in (med["pp"], med["tg"], med["hot_s"]) else med


def frame_baseline(fam: str, win: str, leg: str = "strata",
                   root: pathlib.Path | None = None) -> dict | None:
    """Медиана точек самой рамки на базовом окне - опора относительного порога.

    Постоянный `tg >= 10` откалиброван по заполнению рамки (0,85), а лесенка меряет плотнее
    (0,953): на одной паре осей 256|8 heretic-q4km дала tg 13,9 точкой подборки и 9,2 базовой
    ступенью лесенки - серия встала на базе, хотя окно годное (замер 16.11, 15:04).

    Дни все: лесёнка последних семейств может идти уже после полуночи, и сегодняшний журнал
    к тому времени пуст - база обязана браться из дня съёмки, а не из дня пробуждения.
    """
    return grid_medians(all_days_records(root), fam, win, leg)


def ladder_basis_from_artifact(fam: str, win: str, chars: int,
                               root: pathlib.Path | None = None) -> dict | None:
    """Базовая ступень из артефакта: переснимать её - тратить ~12 мин GPU на мерку, которая
    уже лежит в артефакте (запрет плана «не перемерять клетки, уже закрытые rc=0»).

    Переиспользуется только мера со штампом ТЕКУЩЕЙ сборки: ступень без штампа могла быть
    снята на прежнем движке, а пороги ступени относительные - чужая база меняет вердикт о
    годности окна. Дни все - та же причина, что у frame_baseline.
    """
    return ladder_basis_medians(current_build_rows(all_days_records(root)), fam, win, chars)


def emit(fh, rec: dict, tag: str, rep: int = 0) -> None:
    rec["stamp"] = dt.datetime.now().isoformat(timespec="seconds")
    # Сборка в каждой записи: без неё точки двух движков легли бы в одну медиану, и
    # «сетка снята на новом» нельзя было бы доказать артефактом (как и provenance осей).
    rec.setdefault("build", build_tag(str(rec.get("leg") or "strata")))
    if rep:
        rec["rep"] = rep
    if tag:
        rec["tag"] = tag
    line = json.dumps(rec, ensure_ascii=False)
    print(line, flush=True)
    fh.write(line + "\n")
    fh.flush()


def write_best(fam: str, leg: str, payload: dict) -> pathlib.Path:
    """Лучшая комбинация подбора - отдельным файлом: его читает лесенка, чтобы идти вверх
    с найденными параметрами, а не с табличными."""
    p = PROF_DIR / f"grid16-best-{fam}-{leg}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def best_params(fam: str, leg: str) -> dict:
    p = PROF_DIR / f"grid16-best-{fam}-{leg}.json"
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def best_payload(fam: str, leg: str, win: str, tested: int, got: list[dict],
                 partial: bool = False) -> dict:
    b = max(got, key=lambda r: float(r["pp"]))
    payload = {"family": fam, "leg": leg, "window": win, "combo": b["combo"],
               "pp": b["pp"], "tg": b["tg"], "hot_s": hot_seconds(b),
               "att": b.get("att_mb"), "super": b.get("super"),
               "reserve": b.get("reserve_mib"), "ncmoe": b.get("ncmoe"),
               "stamp": b.get("stamp"), "seconds": b.get("seconds"),
               "tested": tested, "usable": len(got)}
    if partial:
        payload["partial"] = True
    return payload


def tune_windows(windows_arg: str) -> list[str]:
    """Окна подбора: рамка целиком для свипа избыточна (план - максимум), поэтому если
    --windows не сузили, берём самое большое окно рамки."""
    wins = [w.strip() for w in windows_arg.split(",") if w.strip()]
    return [max(WINDOWS, key=lambda w: CTX[w])] if wins == WINDOWS else wins


def run_tune(a: argparse.Namespace) -> int:
    """Шаг 3: свип комбинаций на максимальном окне, отбор по pp при tg >= --min-tg.

    Нога Страты перебирает --tune-combos (att|super[|reserve]), нога llama - смещение
    --n-cpu-moe из --tune-ncmoe относительно табличного значения (форма свипа
    перенесена из coder_grid_2026-11-11.py). Лучшая точка пишется файлом grid16-best-*.
    """
    fams = [f.strip() for f in a.families.split(",") if f.strip()]
    unknown = [f for f in fams if f not in FAMILIES]
    if unknown:
        print(f"[FAIL] неизвестных семейств: {unknown}; известные: {sorted(FAMILIES)}")
        return 2
    legs = [x.strip() for x in a.legs.split(",") if x.strip()]
    bad = [x for x in legs if x not in ("strata", "llama")]
    if bad:
        print(f"[FAIL] неизвестных ног: {bad}")
        return 2
    wins = tune_windows(a.windows)
    print(f"окна подбора: {' '.join(wins)} (без --windows - максимальное окно рамки)", flush=True)
    fuse_s = float(a.max_minutes) * 60.0
    out = SESSION / f"grid16-{dt.date.today():%Y-%m-%d}.jsonl"
    SESSION.mkdir(parents=True, exist_ok=True)
    rc_all = 0
    with out.open("a", encoding="utf-8") as fh:
        for fam in fams:
            for leg in legs:
                for win in wins:
                    combos = (a.tune_combos if leg == "strata" else a.tune_ncmoe)
                    items = [c.strip() for c in combos.split(",") if c.strip()]
                    got: list[dict] = []
                    for i, item in enumerate(items):
                        try:
                            att, super_n, res = parse_combo(item) if leg == "strata" else ("", "", "")
                            ncm = (str(int(llama_point(fam, win)[0]) + int(item))
                                   if leg == "llama" else "")
                        except ValueError as exc:
                            print(f"[FAIL] {exc}", flush=True)
                            return 2
                        stop = preflight_point(fam, win, leg)
                        if stop:
                            emit(fh, {"leg": leg, "family": fam, "window": win, "rc": 2,
                                      "error": stop}, a.tag or "tune")
                            print(f"[STOP] гейт не открылся: {stop}", flush=True)
                            # Победитель из уже снятых годных точек обязан пережить отказ гейта:
                            # 16.11 у kat-q5km пять чистых мер (лучшая 256|8, pp 930.1) пропали,
                            # потому что шестая точка увидела занятый порт и серия вернула 2 до
                            # write_best - лесенка шага 4 осталась без осей.
                            if got:
                                payload = best_payload(fam, leg, win, i, got, partial=True)
                                payload["stop"] = stop
                                p = write_best(fam, leg, payload)
                                print(f"[BEST-PARTIAL] {fam} {leg} {win}: {payload['combo']} -> "
                                      f"pp {payload['pp']:.1f} tg {payload['tg']:.1f} "
                                      f"(годных {len(got)} из снятых {i}, серия прервана), "
                                      f"профиль {p}", flush=True)
                            return 2
                        suffix = f"-t{i + 1}"
                        if leg == "strata":
                            prof = write_profile(fam, win, att, super_n, res, suffix)
                            print(f"=== tune strata {fam} {win} att={att} super={super_n} "
                                  f"res={res or 'таблица'} port={port_of(fam, win, 'strata')} ===",
                                  flush=True)
                            rec = run_strata(fam, win, prof, fuse_s)
                            rec["combo"] = f"{att}|{super_n}" + (f"|{res}" if res else "")
                        else:
                            print(f"=== tune llama {fam} {win} ncmoe={ncm} "
                                  f"(сдвиг {item}) port={port_of(fam, win, 'llama')} ===", flush=True)
                            rec = run_llama(fam, win, fuse_s, ncm, suffix)
                            rec["combo"] = f"ncmoe={ncm} (сдвиг {item})"
                        emit(fh, rec, a.tag or "tune")
                        if stops_series(int(rec.get("rc") or 0), a.keep_going):
                            print(f"[STOP] rc=1 на подборе {fam} {leg} {win} {rec.get('combo')}",
                                  flush=True)
                            return 1
                        if rec.get("rc"):
                            rc_all = max(rc_all, int(rec["rc"]))
                        elif float(rec.get("tg") or 0) >= a.min_tg and rec.get("pp") is not None:
                            got.append(rec)
                        else:
                            print(f"[TUNE] {rec.get('combo')}: tg {rec.get('tg')} < {a.min_tg} "
                                  f"- комбинация снята с отбора", flush=True)
                    if not got:
                        print(f"[FAIL] {fam} {leg} {win}: ни одной годной комбинации "
                              f"(tg >= {a.min_tg}) из {len(items)}", flush=True)
                        rc_all = max(rc_all, 2)
                        continue
                    payload = best_payload(fam, leg, win, len(items), got)
                    p = write_best(fam, leg, payload)
                    print(f"[BEST] {fam} {leg} {win}: {payload['combo']} -> pp {payload['pp']:.1f} "
                          f"tg {payload['tg']:.1f} (из {len(got)} годных), профиль {p}", flush=True)
    print(f"подбор завершён, артефакт: {out}")
    return rc_all


def ladder_windows(start: str, step: int, limit: int) -> list[str]:
    """Ступени лесенки именуются как окна рамки («170k»): шаг кратен 1024, поэтому имя
    разворачивается обратно ровно в то же число токенов через ctx_of («--tokens 0» в иглах)."""
    ctx0, step, limit = ctx_of(start), int(step), int(limit)
    if step <= 0 or step % 1024:
        raise ValueError(f"шаг {step}: ждали кратное 1024 токенов (5120 = 5k, 10240 = 10k)")
    if limit <= 0:
        raise ValueError(f"число ступеней {limit}: ждали хотя бы одну")
    return [f"{(ctx0 + i * step) // 1024}k" for i in range(1, limit + 1)]


def ladder_rungs(start: str, step: int, limit: int) -> list[str]:
    """Ступени лесенки ВМЕСТЕ с базовой: [start] + ladder_windows(start, step, limit).

    Без базовой ступени серия сравнивала бы 160k с заполнением 0.90 (точка рамки из таблицы
    CHARS) и ступени с 0.97 (проектная плотность), а относительный порог заполнения и Δpp
    было бы не от чего отсчитывать. Базовая ступень снимается той же плотностью, что и остальные.
    `limit` - число ступеней НАД базой (смысл ladder_windows не меняется), поэтому точек N+1.
    """
    return [start] + ladder_windows(start, step, limit)


def run_ladder(a: argparse.Namespace) -> int:
    """Шаг 4: лесенка вверх от текущего максимума (только нога Страты - llama упёрлась в RAM).

    Шаг --ladder-step токенов, ступеней --ladder-limit, на каждой --reps снимков и годность
    по медианам (шаг 0). Стоп - первое нарушение pp/tg/времени или первый отказ движка.
    Первой ступенью серии идёт сам --ladder-start: он даёт и базу для Δpp, и базовое заполнение,
    от которого считается порог заполнения остальных ступеней. Все ступени, включая базовую,
    меряются одной плотностью промпта (ladder_chars), иначе «стало/было» сравнивает заполнения.
    Прошедший максимум фиксируется профилем grid16-<fam>-maxwin.json.
    """
    fams = [f.strip() for f in a.families.split(",") if f.strip()]
    unknown = [f for f in fams if f not in FAMILIES]
    if unknown:
        print(f"[FAIL] неизвестных семейств: {unknown}; известные: {sorted(FAMILIES)}")
        return 2
    rungs = ladder_rungs(a.ladder_start, a.ladder_step, a.ladder_limit)
    max_hot = float(a.max_hot_minutes) * 60.0
    # Стена точки = горячее время + право на загрузку модели с диска (18 ГиБ - минуты).
    fuse_s = (float(a.max_minutes) * 60.0) if a.max_minutes else max_hot + LOAD_ALLOW_S
    reps = max(1, int(a.reps))
    out = SESSION / f"grid16-{dt.date.today():%Y-%m-%d}.jsonl"
    SESSION.mkdir(parents=True, exist_ok=True)
    rc_all = 0
    need = max(ladder_chars(w) for w in rungs)
    have, msrc = extend_master(need)
    print(f"лесенка: {', '.join(rungs)} (шаг {a.ladder_step} токенов, базовая ступень "
          f"{a.ladder_start}, снимков {reps}, порог pp>={a.min_pp:.0f} tg>={a.min_tg:.0f} "
          f"горячая<={max_hot / 60:.0f} мин, стена {fuse_s / 60:.0f} мин)", flush=True)
    print(f"промпт: {have} знаков ({msrc}), верхней ступени нужно {need}", flush=True)
    try:
        with out.open("a", encoding="utf-8") as fh:
            for fam in fams:
                params = best_params(fam, "strata")
                used = {k: params.get(k) or "" for k in ("att", "super", "reserve")}
                print(f"--- {fam}: параметры подбора {used or 'таблица (att/res/super по окнам)'}",
                      flush=True)
                best_win, best_meas = "", {}
                fill_baseline, base_fail = None, ""
                fb = frame_baseline(fam, a.ladder_start)
                if fb is None:
                    print(f"[FAIL] {fam}: нет меры рамки на базовом окне {a.ladder_start} - "
                          f"относительный порог годности неоткуда взять; лесенку не идём "
                          f"(это НЕ вердикт об окне)", flush=True)
                    rc_all = max(rc_all, 2)
                    continue
                floor_pp, floor_tg = rung_floors(fb["pp"], fb["tg"], a.min_pp)
                print(f"--- {fam}: пороги ступени от медианы рамки {a.ladder_start} "
                      f"(pp {fb['pp']} tg {fb['tg']} x{fb['n']}) -> pp >= {floor_pp:.1f}, "
                      f"tg >= {floor_tg:.1f}", flush=True)
                # Базовая ступень берётся из артефакта, если она уже снята этой же лесенкой
                # при той же плотности промпта: переснимать - часы GPU на то же самое.
                reused = None if a.rerun_basis else ladder_basis_from_artifact(
                    fam, a.ladder_start, ladder_chars(a.ladder_start))
                if reused:
                    fill_baseline = reused["fill"]
                    godna, why = step_verdict(reused["pp"], reused["tg"], reused["hot_s"],
                                              floor_pp, floor_tg, max_hot)
                    print(f"[BASIS] {fam} {a.ladder_start}: ступень НЕ переснимается, взята из "
                          f"артефакта (x{reused['n']}): pp {reused['pp']} tg {reused['tg']} "
                          f"горячая {reused['hot_s']} с -> {'годна' if godna else 'НЕ годна'} "
                          f"- {why}", flush=True)
                    if not godna:
                        rc_all = max(rc_all, 2)
                        base_fail = why
                        continue
                    best_win = a.ladder_start
                    best_meas = {"pp": reused["pp"], "tg": reused["tg"],
                                 "hot_s": reused["hot_s"], "fill": reused["fill"]}
                for idx, win in enumerate(rungs):
                    chars = ladder_chars(win)
                    if reused and idx == 0:
                        continue
                    recs: list[dict] = []
                    for rep in range(1, reps + 1):
                        stop = preflight_point(fam, win, "strata")
                        if stop:
                            emit(fh, {"leg": "strata", "family": fam, "window": win, "rc": 2,
                                      "error": stop}, a.tag or "ladder", rep if reps > 1 else 0)
                            recs.append({"rc": 2, "error": stop})
                            break
                        prof = write_profile(fam, win, used["att"], used["super"], used["reserve"],
                                             suffix=f"-L{win}")
                        print(f"=== ladder strata {fam} {win} port={port_of(fam, win, 'strata')} "
                              f"chars={chars} ctx={ctx_of(win)} rep={rep}/{reps} ===",
                              flush=True)
                        rec = run_strata(fam, win, prof, fuse_s, chars)
                        rec["basis"] = a.ladder_start
                        rec["rung"] = "basis" if idx == 0 else "step"
                        rec["prompt"] = msrc
                        emit(fh, rec, a.tag or "ladder", rep if reps > 1 else 0)
                        recs.append(rec)
                        if stops_series(int(rec.get("rc") or 0), a.keep_going):
                            print(f"[STOP] rc=1 на лесенке {fam} {win}", flush=True)
                            return 1
                    live = [r for r in recs if not r.get("rc")]
                    pp, tg = (median_of(live, lambda r: r.get("pp")),
                              median_of(live, lambda r: r.get("tg")))
                    hot, fill = median_of(live, hot_seconds), median_of(live, lambda r: r.get("fill"))
                    godna, why = step_verdict(pp, tg, hot, floor_pp, floor_tg, max_hot)
                    if idx == 0:
                        fill_baseline = fill
                    if godna and fill is not None:
                        if fill < FILL_ABS_MIN:
                            godna, why = False, (f"заполнение {fill:.2f} < санитарного "
                                                 f"{FILL_ABS_MIN:.2f}: промпт короче окна {win}, "
                                                 "pp мерил бы не эту ступень")
                        elif idx and fill_baseline and fill < FILL_TOL * fill_baseline:
                            godna, why = False, (f"заполнение {fill:.2f} < {FILL_TOL:.2f} базовой "
                                                 f"ступени ({fill_baseline:.2f}): добивка промпта "
                                                 "не дошла до ступени")
                    print(f"[LADDER] {fam} {win} ({'база' if idx == 0 else 'ступень'}): "
                          f"{'годна' if godna else 'НЕ годна'} - {why}; заполнение "
                          f"{fill if fill is not None else 'нет меры'}, базовое "
                          f"{fill_baseline if fill_baseline is not None else 'нет меры'} "
                          f"(снимков живых {len(live)}/{len(recs)})", flush=True)
                    if not godna:
                        rc_all = max(rc_all, 2)
                        if idx == 0:
                            base_fail = why
                        break
                    best_win, best_meas = win, {"pp": pp, "tg": tg, "hot_s": hot, "fill": fill}
                if best_win:
                    p = fix_max_profile(fam, best_win, used)
                    label = "новый максимум" if best_win != a.ladder_start else "прежний максимум"
                    print(f"[MAX] {fam}: {label} {best_win} (было {a.ladder_start}) "
                          f"pp {best_meas['pp']} tg {best_meas['tg']} "
                          f"горячая {best_meas['hot_s']} с -> {p}", flush=True)
                else:
                    print(f"[MAX] {fam}: ступень над {a.ladder_start} не прошла - максимум "
                          f"остаётся {a.ladder_start}"
                          + (f"; ВНИМАНИЕ: базовая ступень {a.ladder_start} сама не годна "
                             f"({base_fail})" if base_fail else ""), flush=True)
    finally:
        if msrc == "extended" and restore_master():
            print(f"промпт возвращён к эталону: {master_len()} знаков", flush=True)
    print(f"лесенка завершена, артефакт: {out}")
    return rc_all


def fix_max_profile(fam: str, win: str, params: dict) -> pathlib.Path:
    """Фиксация нового максимума профилем: «новое окно» обязано быть воспроизводимо прогоном,
    а не числом из отчёта (критерий приёмки шага 4)."""
    cfg = make_profile(fam, win, params.get("att", ""), params.get("super", ""),
                       params.get("reserve", ""))
    if "tokenizer" not in cfg:
        cfg["tokenizer"] = str(ensure_tokenizer(fam))
    cfg["max_window"] = win
    # Штамп сборки: профиль максимума переживает перепиннинг, а ступень лесенки в своде
    # берётся keep_current_build - без сверки таблица объявила бы «новое окно» с чужой
    # сборки, под которым нет ни одной меры текущей (класс дефекта best kat-iq4xs).
    cfg["build"] = build_tag("strata")
    p = PROF_DIR / f"grid16-{fam}-maxwin.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def read_records(path: pathlib.Path) -> list[dict]:
    rows, bad = [], 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            bad += 1
    if bad:
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: {bad} строк артефакта не являются JSON")
    dirty = [r for r in rows if is_dirty(r)]
    if dirty:
        what = ", ".join("{0} {1} {2} {3} @{4}".format(
            r.get("family"), r.get("leg"), r.get("window"), r.get("tag") or "рамка",
            str(r.get("stamp"))[11:16]) for r in dirty)
        print(f"ГРЯЗЬ: исключено {len(dirty)} записей, начатых внутри окна компиляции "
              f"{windows_str()}: [{what}]")
        rows = [r for r in rows if not is_dirty(r)]
    susp = [r for r in rows if is_suspect(r)]
    if susp:
        print(f"ПОД СОМНЕНИЕМ (не отсеяно): {len(susp)} записей начаты до границы, но закончились "
              f"под компилятором: [{', '.join(str(r.get('stamp'))[11:16] + ' ' + str(r.get('family'))
                                              + ' ' + str(r.get('leg')) + ' ' + str(r.get('window'))
                                              for r in susp)}]")
    named = sorted({build_of(r) for r in rows if build_of(r)})
    if named:
        print(f"СБОРКА в артефакте: {', '.join(named)}; текущая - {build_tag('strata')} "
              f"(strata) / {build_tag('llama')} (llama)"
              + ("; в одной клетке медиана считается по точкам последней сборки"
                 if len(named) > 1 else ""))
    elif rows:
        print(f"СБОРКА: {len(rows)} записей без поля build - это снимок до правки носителя, "
              f"они считаются одной сборкой; текущая - {build_tag('strata')}")
    return rows


def report_cell(rows: list[dict], fam: str, win: str, leg: str) -> str:
    """Ячейка свода: то же правило, что и решение о съёме, а не своя вторая реализация.

    Прежний `cell_of` фильтровал только семейство/окно/ногу и потому показывал в сетке точки
    подбора и лесенки (оси вне рамки), мерки чужой сборки и - после введения `LLAMA_RATIO_MIN` -
    больные llama-точки вытеснения страниц. Свод, который расходится с `grid_medians`, врёт
    дважды: клетка выглядит закрытой скоростью, а `--skip-covered` её же считает незакрытой.
    Отсюда - медиана берётся единственно возможным источником, `grid_medians`.

    Порядок записей учитывается только как ПРИМЕЧАНИЕ: под теми же ключами в файле лежат строки,
    снятые сломанной меркой (16.11 - четыре отказа по мгновенному снимку RAM и 15 точек ноги llama
    без pp/tg), и поздняя неудача должна быть видна, но не имеет права прятать уже снятую и
    посчитанную мерку - иначе свод расходится с `--skip-covered` в сторону «пусто».

    По нескольким живым снимкам - МЕДИАНА, а не среднее: первый прогон семейства всегда
    холодный (kat-iq4xs 64k дала 417,66 pp против 1051 на 80k), и среднее по тройке утаскивает
    ячейку к холодной мере. Медиана из трёх остаётся тёплой, из двух - совпадает со средним.
    """
    pts = [r for r in rows if str(r.get("family")) == fam and str(r.get("window")) == win
           and str(r.get("leg")) == leg]
    if not pts:
        return "-"
    # Чистая мера клетки и решение о съёмке обязаны совпадать: медиана рамки (`grid_medians`)
    # первична, иначе свод врёт в сторону «пусто» там, где `--skip-covered` клетку закрытой
    # считает (ночью 16.11 последние записи heretic-q4km и kat-q5km - отказы носителя, а меры
    # рамки на месте, и `--report` прятал число под «отказ»). Отказ при этом не прячем: прежний
    # контроль требовал именно его видимости, поэтому поздняя неудача дописывается к числу.
    med = grid_medians(rows, fam, win, leg)
    last = pts[-1]
    if med is not None:
        text = (f"{med['pp']:.0f}/{med['tg']:.1f}"
                + (f" x{med['n']}" if med["n"] > 1 else ""))
        # Маркер короткий: колонка свода шириной 22, причина отказа печатается в блоке rc ниже.
        return text + " (+отказ)" if last.get("rc") else text
    if last.get("rc"):
        return f"отказ: {str(last.get('error') or last.get('note') or '')[:44]}"
    return "нет чистой меры"


def report(rows: list[dict]) -> int:
    for leg, label in (("strata", "нога Страты"), ("llama", "нога llama")):
        print(f"\n{label} (pp/tg)")
        print(f"{'семейство':<14} " + " ".join(f"{w:>22}" for w in WINDOWS))
        for fam in FAMILIES:
            cells = [report_cell(rows, fam, w, leg) for w in WINDOWS]
            if all(c == "-" for c in cells):
                continue
            print(f"{fam:<14} " + " ".join(f"{c:>22}" for c in cells))
    measured = [r for r in rows if not r.get("rc")]
    print(f"\nзаписей в артефакте: {len(rows)}, из них со снятой мерой: {len(measured)}")
    for r in rows:
        if r.get("rc"):
            # Поле error в старых записях - список строк (печатались как «['...']»), в новых -
            # строка. Разбор здесь, а не при записи: артефакт append-only и прежние строки
            # не переписываются.
            err = r.get("error") or r.get("note") or ""
            text = " / ".join(str(e) for e in err) if isinstance(err, list) else str(err)
            print(f"  rc={r['rc']} {r.get('family')} {r.get('window')} {r.get('leg')}: "
                  f"{text[:100]}")
    return 0


def reparse(a: argparse.Namespace) -> int:
    """Пересъёмка pp/tg из уже снятых логов ноги llama, когда подвёл разбор, а не замер.

    Запись дописывается в тот же артефакт (файл append-only); сводка берёт последнюю строку
    ключа, поэтому исправленная запись вытесняет битую, а битая остаётся видна.
    """
    path = pathlib.Path(a.reparse) if a.reparse else SESSION / f"grid16-{dt.date.today():%Y-%m-%d}.jsonl"
    if not path.is_file():
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет артефакта {path}")
        return 2
    rows = read_records(path)
    fixed = skipped = 0
    with path.open("a", encoding="utf-8") as fh:
        for r in rows:
            if r.get("leg") != "llama" or not r.get("rc") or r.get("pp"):
                continue
            log = SESSION / f"grid16-{r.get('family')}-{r.get('window')}-llama.log"
            if not log.is_file():
                print(f"  ПРОПУСК {r.get('family')} {r.get('window')}: нет лога {log.name}")
                skipped += 1
                continue
            meas = llama_measures(log.read_text(encoding="utf-8", errors="replace"))
            if "pp" not in meas or "tg" not in meas:
                print(f"  ПРОПУСК {r.get('family')} {r.get('window')}: сводки в логе нет "
                      f"(prompt eval time {meas.get('pp_lines')}, eval time {meas.get('tg_lines')})")
                skipped += 1
                continue
            new = dict(r)
            new.update({k: v for k, v in meas.items() if not k.endswith("_lines")})
            new["rc"] = 0
            new["error"] = None
            used = (new.get("usage") or {}).get("prompt_tokens")
            new["tokens_match"] = (abs(used - meas["prompt_tokens"]) <= 64
                                   if isinstance(used, int) and meas.get("prompt_tokens") else None)
            new["reparse"] = f"16.11: pp/tg пересняты из {log.name} исправленным разбором"
            fh.write(json.dumps(new, ensure_ascii=False) + "\n")
            fixed += 1
            print(f"  {new['family']} {new['window']}: pp {new['pp']} tg {new['tg']} "
                  f"(токены сверены: {new['tokens_match']})")
    print(f"переснято: {fixed}, пропущено: {skipped}; артефакт {path}")
    return 0 if fixed else 2


def plan() -> int:
    print(f"exe Страты: {STRATA_EXE} {'ЕСТЬ' if STRATA_EXE.is_file() else 'НЕТ'}")
    print(f"llama-нога: {LLAMA_BIN / 'llama-server.exe'} "
          f"{'ЕСТЬ' if (LLAMA_BIN / 'llama-server.exe').is_file() else 'НЕТ'}")
    print(f"мастер-промпт: {MASTER} "
          f"{len(MASTER.read_text(encoding='utf-8', errors='replace'))} символов "
          f"(точка 160k просит {CHARS['160k']})")
    print(f"свободно RAM {free_ram_gib():.1f} ГиБ | VRAM занято "
          f"{vram_used_mib()} MiB\n")
    hdr = f"{'семейство':<14} {'модель':<40} " + " ".join(f"{w:>16}" for w in WINDOWS)
    print(hdr)
    for fam, spec in FAMILIES.items():
        cells = []
        for w in WINDOWS:
            att = spec["att"][w] if isinstance(spec["att"], dict) else spec["att"]
            ncm, _, src = spec["llama"][w]
            cells.append(f"r{spec['res'][w]}/a{att} n{ncm}{src}")
        print(f"{fam:<14} {spec['model'].name[:40]:<40} " + " ".join(f"{c:>16}" for c in cells))
    return 0


def selftest() -> int:
    checks = {}
    # Гейт носителя модели (приказ 19.11 - только D: SSD). Ось «не D:» саботируется двумя
    # разными томами: HDD (G:) и второй SSD (C:) - иначе проверка прошла бы на одном
    # совпадении и не отличила бы «не тот том» от «нет пути».
    checks["carrier_gate_accepts_d"] = model_carrier_ok(pathlib.Path(r"D:\Strata\models\a.gguf"))[0]
    _ok_g, why_g = model_carrier_ok(pathlib.Path(r"G:\Strata+Llama\Models\a.gguf"))
    checks["carrier_gate_refuses_hdd_volume"] = not _ok_g and "G:" in why_g
    checks["carrier_gate_refuses_other_ssd"] = not model_carrier_ok(
        pathlib.Path(r"C:\models\a.gguf"))[0]
    checks["carrier_gate_names_allowed_volume"] = "D:" in why_g
    # Живое следствие приказа: семейство, чей файл 16.11 уехал на HDD, больше не снимается.
    _ok_q4, why_q4 = model_carrier_ok(FAMILIES["heretic-q4km"]["model"])
    checks["q4km_family_now_refused"] = not _ok_q4 and "G:" in why_q4
    checks["iq4xs_family_still_allowed"] = model_carrier_ok(FAMILIES["kat-iq4xs"]["model"])[0]
    # Ожидание свободного порта/VRAM (правка 19.11): без него серия отклоняла точку за 2 секунды,
    # пока остаток прежнего прогона держал порт 46 минут. Каждый саботаж - своя ось отказа.
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    busy_port = srv.getsockname()[1]
    _f, _u, _w = wait_gpu_free(busy_port, timeout_s=0, probe_s=1)
    checks["wait_port_busy_returns_false"] = _f is False
    checks["wait_port_busy_reports_waited"] = _w == 0
    srv.close()
    checks["wait_port_frees_after_close"] = wait_gpu_free(busy_port, timeout_s=0, probe_s=1)[0] is True
    _vram = vram_used_mib
    globals()["vram_used_mib"] = lambda: 5000          # карта занята чужим процессом
    _f2, _u2, _w2 = wait_gpu_free(busy_port, timeout_s=30, probe_s=15)
    globals()["vram_used_mib"] = _vram
    checks["wait_vram_busy_times_out"] = _u2 == 5000 and _w2 == 30
    checks["wait_vram_busy_keeps_port_free"] = _f2 is True
    # Гейт `--skip-covered` (шаг 2: очередь llama-доборки звала окна шире, чем не хватает).
    # Решение о съёме - «сколько чистых мерок рамки текущей сборки в клетке» - принимает
    # run_series (проводка покрыта series_skip_covered_test_2026-11-16.py), здесь проверяется
    # сама мера: что в неё попадает и что отсеивается. Каждая ось саботируется отдельно: если
    # мера станет слишком щедрой, флаг пропустит пустую клетку и сводка выйдет с дырой; если
    # слишком строгой - переснимет закрытое часами GPU.
    cov_row = {"family": "kat-q5km", "leg": "llama", "window": "96k", "rc": 0,
               "pp": 700.0, "tg": 12.0, "tag": "", "stamp": "2026-11-16T09:00:00"}
    measures = lambda row: cell_measures([dict(row)], "kat-q5km", "96k", "llama")
    checks["skip_covered_counts_clean_cell"] = measures(cov_row) == 1
    checks["skip_covered_counts_two_repeats"] = cell_measures(
        [dict(cov_row), dict(cov_row, pp=710.0)], "kat-q5km", "96k", "llama") == 2
    checks["skip_covered_rejects"] = all(
        measures(sab) == 0 for sab in (
            dict(cov_row, rc=1),                                   # отказ, а не мера
            dict(cov_row, tag="tune"),                             # вне правила рамки
            dict(cov_row, stamp="2026-11-16T14:50:00"),            # окно компиляции
            dict(cov_row, family="kat-iq4xs"),                     # другая модель
            dict(cov_row, window="64k"),                           # другое окно
            dict(cov_row, leg="strata"))                           # другая нога
    )
    # Сборка - не ось «есть мера / нет», а ось СКОЛЬКО мерок в счёт: после перепиннинга на
    # новый движок повтор считается только точками новой сборки, иначе `--skip-covered`
    # сослался бы на мерку старого движка и не добрал повтор.
    two_builds = [dict(cov_row, build=r"F:\tmp\sync1622-build-llama"),
                  dict(cov_row, build=r"F:\tmp\sync1636-build-llama", pp=690.0)]
    checks["skip_covered_counts_current_build"] = (
        cell_measures(two_builds, "kat-q5km", "96k", "llama") == 1)
    # Снимок покрытия обязан переживать полночь (все съёмочные дни) и не принимать меру
    # без штампа за покрытие текущей сборки. controls идут на временных журналах, а не на
    # живых: живые меняются каждый час, и утверждение на них было бы непостоянным.
    snap_row = {"family": "kat-q5km", "leg": "llama", "window": "96k", "rc": 0,
                "pp": 700.0, "tg": 12.0, "tag": "", "build": build_tag("llama")}
    with tempfile.TemporaryDirectory() as td:
        troot = pathlib.Path(td)
        old_day = troot / "2026-11-16_session"
        new_day = troot / "2026-11-17_session"
        for d, day in ((old_day, "2026-11-16"), (new_day, "2026-11-17")):
            d.mkdir()
            (d / f"grid16-{day}.jsonl").write_text(
                json.dumps(dict(snap_row, stamp=f"{day}T09:00:00")) + "\n", encoding="utf-8")
        checks["snapshot_reads_previous_day"] = len(covered_snapshot(troot)) == 2
        checks["snapshot_counts_previous_day_as_covered"] = cell_measures(
            covered_snapshot(troot), "kat-q5km", "96k", "llama") == 2
        (old_day / "grid16-2026-11-16.jsonl").write_text(
            json.dumps(dict(snap_row, build="", stamp="2026-11-16T09:00:00")) + "\n",
            encoding="utf-8")
        checks["snapshot_unstamped_is_not_coverage"] = len(covered_snapshot(troot)) == 1
        (old_day / "grid16-2026-11-16.jsonl").write_text(
            json.dumps(dict(snap_row, build="__чужая-сборка__",
                            stamp="2026-11-16T09:00:00")) + "\n", encoding="utf-8")
        checks["snapshot_foreign_build_is_not_coverage"] = len(covered_snapshot(troot)) == 1
        frame_row = {"family": "kat-q5km", "leg": "strata", "window": "160k", "rc": 0,
                     "pp": 850.0, "tg": 13.0, "tag": "", "build": build_tag("strata"),
                     "prefill_ms": 1000.0, "gen_ms": 1000.0, "chars": 440000,
                     "stamp": "2026-11-16T09:00:00"}
        old_file = old_day / "grid16-2026-11-16.jsonl"
        new_file = new_day / "grid16-2026-11-17.jsonl"
        old_file.write_text(json.dumps(frame_row) + "\n", encoding="utf-8")
        new_file.write_text("", encoding="utf-8")
        checks["frame_baseline_reads_previous_day"] = frame_baseline(
            "kat-q5km", "160k", root=troot) is not None
        old_file.write_text(json.dumps(dict(frame_row, build="__прежняя-сборка__")) + "\n",
                            encoding="utf-8")
        new_file.write_text(json.dumps(dict(frame_row, pp=900.0,
                                            stamp="2026-11-17T09:00:00")) + "\n",
                            encoding="utf-8")
        fb = frame_baseline("kat-q5km", "160k", root=troot) or {}
        checks["frame_baseline_prefers_current_build"] = fb.get("pp") == 900.0
        ladder_row = dict(frame_row, tag="ladder", point={"chars": 440000})
        old_file.write_text(json.dumps(ladder_row) + "\n", encoding="utf-8")
        new_file.write_text("", encoding="utf-8")
        checks["ladder_basis_reads_previous_day"] = ladder_basis_from_artifact(
            "kat-q5km", "160k", 440000, root=troot) is not None
        old_file.write_text(json.dumps(dict(ladder_row, build="")) + "\n", encoding="utf-8")
        checks["ladder_basis_unstamped_is_not_reused"] = ladder_basis_from_artifact(
            "kat-q5km", "160k", 440000, root=troot) is None
    # Отсев вытеснения страниц по llama-ноге (LLAMA_RATIO_MIN): обязан резать больное, не трогать
    # здоровое и молчать, когда сравнивать не с чем. Без этой меры свод 17:07 выдал бы 283 и 56 pp
    # как скорость модели heretic-q5km на 128k и 160k, а `--skip-covered` счёл бы такие клетки
    # закрытыми и не дал бы их переснять.
    thrash_row = {"family": "f", "leg": "llama", "window": "160k", "rc": 0, "pp": 700.0,
                  "tg": 12.0, "tag": "", "stamp": "2026-11-16T09:00:00"}
    strata_ref = {"family": "f", "leg": "strata", "window": "160k", "rc": 0, "pp": 900.0,
                  "tg": 13.0, "tag": "", "stamp": "2026-11-16T09:00:00"}

    def llama_med(pp, ref=True):
        rows = [dict(thrash_row, pp=pp)] + ([dict(strata_ref)] if ref else [])
        return grid_medians(rows, "f", "160k", "llama")

    checks["llama_ratio_keeps_healthy"] = llama_med(650.0) is not None      # 0,72 от 900
    checks["llama_ratio_keeps_boundary"] = llama_med(450.0) is not None     # ровно 0,5
    checks["llama_ratio_drops_thrash"] = llama_med(300.0) is None           # 0,33 - болезнь
    checks["llama_ratio_needs_reference"] = llama_med(50.0, ref=False) is not None
    checks["llama_ratio_leaves_strata_alone"] = grid_medians(
        [dict(strata_ref, pp=1.0)], "f", "160k", "strata")["pp"] == 1.0
    # Свод обязан решать по тому же правилу, что и съёмка, а не по последней строке ключа.
    # Ночью 16.11 последние записи в клетках heretic-q4km и kat-q5km - отказы носителя, чистые
    # меры рамки при этом на месте, и `--report` печатал «отказ» там, где `grid16_gap` считал
    # клетку закрытой. Три контроля: медиана сильнее последнего отказа / отказ виден, когда
    # чистой меры нет / больная llama-точка НЕ выдаётся за отказ.
    # Разбор compute-строк: 18.11 драйвер стал отдавать WDDM-графику с used_memory=[N/A]
    # (7 процессов, карта при этом свободна, 173 MiB) - прежний разбор давал «не ответил»
    # на все точки; 15 отказов head-coder 15:46 и 4 дыры llama kat-q5km 16.11 - этот класс.
    va, unknown = parse_vram_apps("4152, [N/A]\n892, [N/A]\n")
    checks["vram_na_lines_signal_whole_gpu"] = va == 0 and unknown is True
    vb, _ = parse_vram_apps("123, 100\n456, 200\n")
    checks["vram_numeric_rows_sum"] = vb == 300
    vc, _ = parse_vram_apps("123, 100\n456, 200\nbad-line\n")
    checks["vram_garbage_line_refuses"] = vc is None
    checks["vram_na_plus_numbers"] = parse_vram_apps("1, 50\n2, [N/A]\n") == (50, True)
    frame_row = {"family": "f", "leg": "strata", "window": "96k", "rc": 0, "pp": 1000.0,
                 "tg": 15.0, "tag": "", "stamp": "2026-11-16T09:00:00"}
    fail_row = dict(frame_row, rc=2, pp=None, tg=None, error="nvidia-smi не ответил")
    both = report_cell([frame_row, fail_row], "f", "96k", "strata")
    checks["report_prefers_median_over_last_failure"] = (
        both.startswith("1000/15.0") and "отказ" in both and len(both) <= 22)
    checks["report_shows_failure_without_clean_measure"] = (
        report_cell([fail_row], "f", "96k", "strata").startswith("отказ:"))
    checks["report_thrash_is_not_an_failure"] = report_cell(
        [frame_row, dict(strata_ref, leg="llama", window="96k", pp=300.0)],
        "f", "96k", "llama") == "нет чистой меры"
    # Победитель подбора обязан пережить отказ гейта на СЛЕДУЮЩЕЙ точке: 16.11 у kat-q5km
    # пять чистых мер пропали из-за занятого порта на шестой, и лесенка шага 4 осталась без осей.
    # Саботаж каждой оси: победитель - максимум pp, а не последняя точка; прерванная серия
    # помечена partial и tested по числу СНЯТЫХ точек; полная серия флага не носит.
    tune_got = [{"combo": "256|4", "pp": 849.0, "tg": 12.2, "att_mb": 256, "super": 4},
                {"combo": "256|8", "pp": 930.1, "tg": 13.1, "att_mb": 256, "super": 8},
                {"combo": "256|1", "pp": 502.1, "tg": 13.3, "att_mb": 256, "super": 1}]
    part = best_payload("kat-q5km", "strata", "160k", 5, tune_got, partial=True)
    full = best_payload("kat-q5km", "strata", "160k", 6, tune_got)
    checks["best_partial_keeps_max_pp_winner"] = (
        part["combo"] == "256|8" and part["pp"] == 930.1 and part["super"] == 8)
    checks["best_partial_marks_interrupted_series"] = (
        part["partial"] is True and part["tested"] == 5 and part["usable"] == 3)
    checks["best_full_series_has_no_partial_flag"] = (
        "partial" not in full and full["tested"] == 6 and full["combo"] == "256|8")
    ns = parser().parse_args(["--run", "heretic-q4km", "--legs", "strata"])
    ns_tag = parser().parse_args(["--run", "kat-q5km", "--tag", "retry-tokfix"])
    ns_rep = parser().parse_args(["--run", "kat-iq4xs", "--reps", "3", "--max-minutes", "15"])
    ns_tune = parser().parse_args(["--run", "kat-iq4xs", "--tune"])
    ns_lad = parser().parse_args(["--run", "kat-iq4xs", "--ladder", "--ladder-start", "170k",
                                  "--ladder-step", "5120", "--reps", "3"])
    checks["cli_wiring"] = (ns.families == "heretic-q4km" and ns.legs == "strata"
                            and ns.windows == ",".join(WINDOWS) and ns.tag == ""
                            and ns_tag.tag == "retry-tokfix"
                            and (ns.reps, ns.max_minutes) == (1, 0.0)
                            and (ns_rep.reps, ns_rep.max_minutes) == (3, 15.0)
                            and (ns_tune.tune, ns_tune.ladder) == (True, False)
                            and (ns_lad.ladder_start, ns_lad.ladder_step, ns_lad.reps)
                            == ("170k", 5120, 3)
                            and (ns_lad.min_pp, ns_lad.min_tg, ns_lad.max_hot_minutes)
                            == (MIN_PP, MIN_TG, MAX_HOT_S / 60.0))
    checks["rc_semantics"] = (stops_series(1, False) is True and stops_series(2, False) is False
                              and stops_series(1, True) is False and stops_series(0, False) is False)
    # Ожидание памяти: невозможный гейт обязан дождаться таймаута (а не отказать мгновенно),
    # выполнимый - выйти сразу (не сжигать 4 с на каждой здоровой точке).
    slow_ram, slow_waited = wait_ram(10.0 ** 9, timeout_s=4, probe_s=2)
    fast_ram, fast_waited = wait_ram(0.001, timeout_s=4, probe_s=2)
    checks["ram_wait_settle"] = (slow_ram < 10.0 ** 9 and slow_waited == 4
                                 and fast_ram >= 0.001 and fast_waited == 0)
    checks["plan_generator"] = False
    try:
        cfg = make_profile("huihui-q5km", "128k")
        args = cfg["args"]
        checks["plan_generator"] = (
            value_of(args, "--max-context") == "131072" and cfg["exe"] == str(STRATA_EXE)
            and cfg["env"]["STRATA_Q36_SUPER_CHUNK"] == "4" and "tokenizer" not in cfg
            and value_of(args, "--mtp") == "0" and "--no-graph" in args
            and cfg["log"].endswith("grid16-huihui-q5km-128k-strata.log"))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        checks["plan_generator"] = f"исключение: {exc}"
    cfg2 = make_profile("kat-iq4xs", "160k")
    checks["att_160k_and_super8"] = (value_of(cfg2["args"], "--att-mb") == "512"
                                     and cfg2["env"]["STRATA_Q36_SUPER_CHUNK"] == "8"
                                     and value_of(cfg2["args"], "--vram-reserve-mib") == "512")
    checks["ports_unique"] = len({port_of(f, w, l) for f in FAMILIES for w in WINDOWS
                                  for l in ("strata", "llama")}) == len(FAMILIES) * len(WINDOWS) * 2
    checks["port_busy_detected"] = not port_free_port_probe()
    try:
        checks["ram_probe"] = free_ram_gib() > 0
    except OSError as exc:
        checks["ram_probe"] = f"исключение: {exc}"
    def rpt_rows(leg, *pts):
        return [dict(p, family="f", window="160k", leg=leg,
                     stamp="2026-11-16T09:00:00") for p in pts]

    checks["report_cell"] = (report_cell([], "f", "160k", "strata") == "-"
                             and report_cell(rpt_rows("strata", {"rc": 2, "error": "нет модели"}),
                                             "f", "160k", "strata").startswith("отказ")
                             and report_cell(rpt_rows("strata", {"pp": 100.0, "tg": 20.0},
                                                      {"pp": 200.0, "tg": 40.0}),
                                             "f", "160k", "strata") == "150/30.0 x2"
                             # битая запись, а поверх неё живая, - точка считается снятой
                             and report_cell(rpt_rows("strata", {"rc": 2, "error": "нет меры"},
                                                      {"rc": 0, "pp": 900.0, "tg": 20.0}),
                                             "f", "160k", "strata") == "900/20.0"
                             # и наоборот: живая, заглушённая отказом позже, - число остаётся,
                             # но неудача последней попытки дописана к нему коротким маркером
                             # (колонка шириной 22, причина - в блоке rc ниже)
                             and report_cell(rpt_rows("strata", {"rc": 0, "pp": 900.0, "tg": 20.0},
                                                      {"rc": 2, "error": "порт занят"}),
                                             "f", "160k", "strata") == "900/20.0 (+отказ)")
    # Свод обязан врать одинаково с решением о съёме: больная llama-точка и точка подбора
    # (тег вне рамки) не показываются как скорость, иначе «клетка закрыта» в таблице и
    # «клетка пуста» для --skip-covered живут в одном артефакте.
    checks["report_cell_uses_grid_rule"] = (
        report_cell(rpt_rows("llama", {"pp": 300.0, "tg": 12.0})
                    + rpt_rows("strata", {"pp": 900.0, "tg": 13.0}),
                    "f", "160k", "llama") == "нет чистой меры"
        and report_cell(rpt_rows("llama", {"pp": 700.0, "tg": 12.0, "tag": "tune"})
                        + rpt_rows("strata", {"pp": 900.0, "tg": 13.0}),
                        "f", "160k", "llama") == "нет чистой меры"
        and report_cell(rpt_rows("llama", {"pp": 700.0, "tg": 12.0})
                        + rpt_rows("strata", {"pp": 900.0, "tg": 13.0}),
                        "f", "160k", "llama") == "700/12.0")
    # Разбор сводки llama-ноги на дословных строках живого лога (правопричлененные числа) и
    # саботаж: одна только строка prompt eval time не должна породить tg.
    real_log = ("1.53.964.460 I slot print_timing: id  0 | task 0 | prompt processing, "
                "n_tokens =  57344, t =  62.36 s / 919.50 tokens per second\n"
                "2.17.050.859 I slot print_timing: id  0 | task 0 | prompt eval time =  "
                " 72695.41 ms / 64651 tokens (    1.12 ms per token,   889.34 tokens per second)\n"
                "2.17.050.868 I slot print_timing: id  0 | task 0 |        eval time =  "
                " 12755.05 ms /   256 tokens (   50.02 ms per token,    19.99 tokens per second)\n"
                "2.17.050.870 I slot print_timing: id  0 | task 0 |       total time =   85450.46 ms")
    lm = llama_measures(real_log)
    checks["llama_timing_parse"] = (lm.get("pp") == 889.34 and lm.get("tg") == 19.99
                                    and lm.get("prompt_tokens") == 64651 and lm.get("gen_tokens") == 256
                                    and lm.get("pp_lines") == 1 and lm.get("tg_lines") == 1)
    sabotage = llama_measures(real_log.splitlines()[1])
    checks["llama_timing_sabotage"] = ("tg" not in sabotage and sabotage.get("tg_lines") == 0
                                       and sabotage.get("pp") == 889.34)
    # Каталог токенизатора для модели без пака: ПОЛНЫЙ набор донора + шаблон из gguf.
    # Прежняя мерка проверяла три имени из своей же константы и потому не увидела, что
    # serve читает ещё token_type.json (server.py:10170) - пять точек huihui легли rc=1.
    try:
        tok = ensure_tokenizer("huihui-q5km")
        # Layout 0.2.16: gguf_reader переехал в engine/terminal/tools (в engine/tools остались
        # только BENCH.bat и bench/), поэтому прежний путь давал ModuleNotFoundError в selftest.
        sys.path.insert(0, str(ENGINE / "terminal" / "tools"))
        from gguf_reader import GGUFFile
        native = GGUFFile(FAMILIES["huihui-q5km"]["model"]).metadata.get("tokenizer.chat_template")
        on_disk = (tok / TEMPLATE_NAME).read_bytes()
        src = pack_tokenizer_src()
        checks["tokenizer_build"] = (not tokenizer_diff(tok, src)
                                     and (tok / "token_type.json").is_file()
                                     and on_disk == native.encode() and native.startswith("{%"))
    except (OSError, ValueError) as exc:
        checks["tokenizer_build"] = f"исключение: {exc}"
    # Саботаж той же мерки: каталог без token_type.json обязан быть признан неполным,
    # иначе контроль остаётся слепым ровно к тому дефекту, который мы чиним.
    try:
        src = pack_tokenizer_src()
        sab = PROF_DIR / "_sabotage-tokenizer"
        sab.mkdir(parents=True, exist_ok=True)
        for f in src.iterdir():
            if f.is_file() and f.name != "token_type.json":
                (sab / f.name).write_bytes(f.read_bytes())
        checks["tokenizer_sabotage"] = any("token_type.json" in d for d in tokenizer_diff(sab, src))
        for f in sab.iterdir():
            f.unlink()
        sab.rmdir()
    except OSError as exc:
        checks["tokenizer_sabotage"] = f"исключение: {exc}"
    # И приёмка конца: что реально легло в прогонный файл, а не в словесный профиль.
    # (16.11: write_profile пересчитывал конфиг и терял покрытие токенизатора - мерка по
    #  make_profile этого не видела.)
    try:
        prof = write_profile("huihui-q5km", "64k")
        pcfg = json.loads(prof.read_text(encoding="utf-8"))
        tok_dir = pathlib.Path(pcfg.get("tokenizer") or "_нет_поля_")
        checks["write_profile_endtoend"] = (tok_dir.is_dir()
                                            and not tokenizer_diff(tok_dir, pack_tokenizer_src())
                                            and (tok_dir / TEMPLATE_NAME).is_file()
                                            and int(pcfg["port"]) == port_of("huihui-q5km", "64k", "strata"))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        checks["write_profile_endtoend"] = f"исключение: {exc}"
    # Медиана обязана считать и тройку повторов, и пару из --tag repeat: среднее по тройке
    # утаскивает ячейку к холодной мере, поэтому report_cell - именно медиана (шаг 0).
    checks["report_median"] = (report_cell(rpt_rows("strata", {"pp": 900.0, "tg": 20.0},
                                                    {"pp": 400.0, "tg": 19.0},
                                                    {"pp": 950.0, "tg": 21.0}),
                                           "f", "160k", "strata") == "900/20.0 x3"
                               and report_cell(rpt_rows("strata", {"pp": 100.0, "tg": 10.0},
                                                        {"pp": 300.0, "tg": 30.0},
                                                        {"pp": 200.0, "tg": 20.0}),
                                               "f", "160k", "strata") == "200/20.0 x3")
    # Предохранитель снимает дерево процессов, а не прямого child-а: проверяем на живом
    # родителе-в-родителе. Если kill_tree не дойдёт до внука, taskkill по его pid вернёт 0
    # (процесс жив) и контроль покраснеет.
    try:
        code = ("import subprocess,sys,time;"
                "g=subprocess.Popen([sys.executable,'-c','import time;time.sleep(300)']);"
                "print(g.pid,flush=True);time.sleep(300)")
        kid = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE,
                               text=True, encoding="utf-8")
        grandchild = int(kid.stdout.readline())
        kill_tree(kid.pid)
        kid.wait(timeout=30)
        probe = subprocess.run(["taskkill", "/F", "/PID", str(grandchild)], capture_output=True,
                               encoding="utf-8", errors="replace", timeout=30)
        checks["kill_tree_real"] = kid.poll() is not None and probe.returncode != 0
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        checks["kill_tree_real"] = f"исключение: {exc}"
    # Шаг 3-4: разбор окна вне рамки, имена ступеней лесенки, годность ступени и перебивание
    # параметров в профиле. Без этих контролей «170k» молча дала бы KeyError в живом прогоне
    # через 20 минут загрузки модели.
    checks["window_parse"] = (ctx_of("96k") == 98304 and ctx_of("170k") == 174080
                              and ctx_of("174080") == 174080 and chars_of("160k") == CHARS["160k"]
                              and 2.85 <= chars_of("170k") / ctx_of("170k") <= 2.95
                              and chars_of("170k") > CHARS["160k"])
    try:
        ctx_of("abc")
        checks["window_parse_sabotage"] = "окно abc не подняло ValueError"
    except ValueError:
        checks["window_parse_sabotage"] = True
    checks["ladder_steps"] = (ladder_windows("160k", 10240, 4) == ["170k", "180k", "190k", "200k"]
                              and [ctx_of(w) for w in ladder_windows("160k", 5120, 2)]
                              == [168960, 174080]
                              and all(port_of("kat-iq4xs", w, "strata")
                                      not in {port_of("kat-iq4xs", x, l) for x in WINDOWS
                                              for l in ("strata", "llama")}
                                      for w in ladder_windows("160k", 10240, 6)))
    for bad_step, bad_limit in ((7777, 4), (10240, 0)):
        try:
            ladder_windows("160k", bad_step, bad_limit)
            checks["ladder_steps_sabotage"] = f"шаг {bad_step}/{bad_limit} принят"
            break
        except ValueError:
            checks["ladder_steps_sabotage"] = True
    # Лесенка: базовая ступень в серии, единая плотность промпта на все ступени и то, что
    # run_strata принимает длину промпта пятым аргументом (иначе живой прогон узнает об этом
    # TypeError'ом через 20 минут загрузки модели).
    checks["ladder_rungs"] = (ladder_rungs("160k", 10240, 4)
                              == ["160k", "170k", "180k", "190k", "200k"]
                              # --ladder-limit = ступеней НАД базой, поэтому точек в серии N+1
                              and len(ladder_rungs("160k", 10240, 1)) == 2
                              and ladder_rungs("160k", 10240, 1)[0] == "160k"
                              and [ctx_of(w) for w in ladder_rungs("160k", 10240, 3)]
                              == sorted(ctx_of(w) for w in ladder_rungs("160k", 10240, 3)))
    checks["ladder_chars_series"] = (ladder_chars("160k") == 475000
                                     and ladder_chars("170k") == chars_of("170k")
                                     and all(abs(ladder_chars(w) / ctx_of(w)
                                                 - CHARS["64k"] / CTX["64k"]) < 0.01
                                             for w in ladder_rungs("160k", 10240, 6))
                                     # базовая ступень плотнее точки рамки той же длины: Δpp и
                                     # порог заполнения отсчитываются от одного заполнения
                                     and ladder_chars("160k") > CHARS["160k"])
    # Саботаж: если бы базовая ступень бралась из таблицы CHARS, её плотность отличалась бы от
    # плотности ступеней сильнее FILL_TOL - относительный гейт краснил бы здоровую серию.
    checks["ladder_chars_sabotage"] = (chars_of("160k")
                                       < FILL_TOL * ladder_chars("160k"))
    try:
        run_strata("kat-iq4xs", "170k", pathlib.Path(r"E:\tmp\grid16_no_such_profile.json"),
                   0.0, ladder_chars("170k"))
        checks["ladder_chars_arg"] = "профиль не найден, но и TypeError не поднялся - странно"
    except TypeError as exc:
        checks["ladder_chars_arg"] = f"run_strata не принимает chars: {exc}"
    except OSError:
        checks["ladder_chars_arg"] = True
    checks["step_verdict_edges"] = (step_verdict(200.0, 10.0, 900.0)[0] is True
        and step_verdict(199.9, 20.0, 60.0)[0] is False
        and step_verdict(900.0, 9.9, 60.0)[0] is False
        and step_verdict(900.0, 20.0, 900.1)[0] is False
        and step_verdict(None, 20.0, 60.0)[0] is False
        and step_verdict(900.0, 20.0, None)[0] is False
        and "горячая" in step_verdict(900.0, 20.0, 901.0)[1])
    checks["hot_seconds_excl_load"] = (hot_seconds({"prefill_ms": 60000.0, "gen_ms": 30000.0}) == 90.0
                                       and hot_seconds({"prefill_ms": 60000.0}) is None
                                       and hot_seconds({}) is None)
    checks["combo_parse"] = (parse_combo("512|4") == ("512", "4", "")
                             and parse_combo("256|8|1024") == ("256", "8", "1024")
                             # решётка плана {256|4, 512|4, 128|4, 256|8, 256|1} - дефолт флага
                             and [parse_combo(c)[:2]
                                  for c in parser().parse_args([]).tune_combos.split(",")]
                             == [("256", "4"), ("512", "4"), ("128", "4"), ("256", "8"), ("256", "1")])
    for bad_combo in ("512x4", "512|", "|4", "512|4|abc", ""):
        try:
            parse_combo(bad_combo)
            checks["combo_parse_sabotage"] = f"комбинация {bad_combo!r} принята"
            break
        except ValueError:
            checks["combo_parse_sabotage"] = True
    checks["tune_default_window"] = (tune_windows(",".join(WINDOWS)) == ["160k"]
                                     and tune_windows("128k,160k") == ["128k", "160k"])
    checks["llama_point_fallback"] = (llama_point("huihui-q5km", "160k") == ("32", "2048", "мера")
                                      and llama_point("huihui-q5km", "170k")
                                      == llama_point("huihui-q5km", "160k"))
    try:
        cfg3 = make_profile("heretic-q4km", "170k", "512", "8", "1024")
        checks["profile_override_ladder"] = (
            value_of(cfg3["args"], "--max-context") == "174080"
            and value_of(cfg3["args"], "--att-mb") == "512"
            and value_of(cfg3["args"], "--vram-reserve-mib") == "1024"
            and cfg3["env"]["STRATA_Q36_SUPER_CHUNK"] == "8"
            and cfg3["log"].endswith("grid16-heretic-q4km-170k-strata.log")
            # базовые оси окна вне рамки берутся с 160k: mtp/prefill/kv не должны уехать
            and value_of(cfg3["args"], "--mtp") == "0" and value_of(cfg3["args"], "--prefill") == PREFILL)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        checks["profile_override_ladder"] = f"исключение: {exc}"
    # Добивка промпта - на временных файлах: живой E:\tmp\master.txt есть носитель меры
    # рамки, трогать его в selftest нельзя.
    try:
        base_t, bak_t = PROF_DIR / "_selftest-master.txt", PROF_DIR / "_selftest-master.orig.txt"
        if bak_t.is_file():
            bak_t.unlink()
        base_t.write_text("а" * 500, encoding="utf-8")
        have1, src1 = extend_master(1200, base_t, bak_t)
        grown = base_t.read_text(encoding="utf-8")
        # Второй вызов на РАСШИРЕННОМ файле: расхождение с эталонной копией узнаётся, файл
        # откатывается к эталону и дотягивается до новой длины - префикс остаётся прежним.
        have2, src2 = extend_master(900, base_t, bak_t)
        restore_master(base_t, bak_t)
        have3, src3 = extend_master(100, base_t, bak_t)      # эталон уже длиннее запроса
        base_t.write_text("м" * 900, encoding="utf-8")       # хвост прерванного прогона
        have4, src4 = extend_master(10, base_t, bak_t)
        checks["master_extend"] = (
            {"вызов1": (have1, src1), "вызов2": (have2, src2), "вызов3": (have3, src3),
             "вызов4": (have4, src4), "длина1": len(grown), "копия": bak_t.read_text("utf-8"),
             "после4": base_t.read_text("utf-8")}
            == {"вызов1": (1200, "extended"), "вызов2": (900, "extended"),
                "вызов3": (500, "unchanged"), "вызов4": (500, "unchanged"), "длина1": 1200,
                "копия": "а" * 500, "после4": "а" * 500}
            and grown[:500] == "а" * 500 and "а" * 500 in grown[502:])
        base_t.write_text("мусор", encoding="utf-8")
        checks["master_restore"] = (restore_master(base_t, bak_t) is True
                                    and base_t.read_text(encoding="utf-8") == "а" * 500
                                    and restore_master(base_t, bak_t) is False)
        for f in (base_t, bak_t):
            f.unlink()
    except OSError as exc:
        checks["master_extend"] = f"исключение: {exc}"
    # Живой промпт рамки: инвариант - совпадение с эталонной копией (master_etalon_ok), а не
    # «копии быть не должно». Прежний контроль краснел после любой состоявшейся лесенки:
    # extend_master создаёт копию, а конец прогона откатывает файл к эталону, и копия остаётся
    # побайтно равной живому файлу. Моя же первая правка этого контроля построена на ложном
    # факте («мастер добит до 438 034 знаков») - я перепутала байты и знаки: у файла
    # 444 169 байт = 430 080 знаков, он цел.
    checks["master_etalon_ok"] = (master_etalon_ok() and master_len() == 430_080)
    t1, t2 = PROF_DIR / "_selftest-ok.txt", PROF_DIR / "_selftest-bak.txt"
    try:
        t1.write_text("а" * 4096, encoding="utf-8")
        t2.write_text("а" * 4096, encoding="utf-8")
        same = master_etalon_ok(t1, t2)
        t2.write_text("б" * 4096, encoding="utf-8")
        differ = master_etalon_ok(t1, t2)
        t2.unlink()
        nolang = master_etalon_ok(t1, t2)          # копии нет, длина не эталон -> отказ
        t1.unlink()
        gone = master_etalon_ok(t1, t2)            # нет живого файла -> отказ
        checks["master_etalon_sabotage"] = same is True and differ is False and nolang is False \
            and gone is False
    except OSError as exc:
        checks["master_etalon_sabotage"] = f"исключение: {exc}"
    for f in (t1, t2):
        if f.is_file():
            f.unlink()
    # Грязное окно: граница по СТАРТУ (решение пользователя «да, с 14:40»), а пересечение по
    # длительности - только пометка: иначе под отсечение попала бы базовая чистая точка 14:35:53.
    checks["dirty_window_overlap"] = (
        is_dirty({"stamp": "2026-11-16T14:52:31", "seconds": 700}) is True
        and is_dirty({"stamp": "2026-11-16T14:35:00", "seconds": 600}) is False
        and is_suspect({"stamp": "2026-11-16T14:35:00", "seconds": 600}) is True
        and is_dirty({"stamp": "2026-11-16T15:13:30", "seconds": 60}) is False
        and is_dirty({"stamp": "2026-11-16T14:20:00", "seconds": 60}) is False
        and is_suspect({"stamp": "2026-11-16T14:20:00", "seconds": 60}) is False
        and is_suspect({"stamp": "2026-11-16T15:20:00", "seconds": 60}) is False
        and is_dirty({"pp": 900.0}) is False
        and is_dirty({"stamp": "не дата"}) is False)
    # Грязь обязана исчезать и в медиане рамки, и в переиспользовании базовой ступени, и в
    # самом чтении артефакта - иначе сводка возьмёт число, снятое под компилятором.
    checks["dirty_excluded_from_medians"] = (
        grid_medians([{"family": "f", "leg": "strata", "window": "160k", "rc": 0,
                       "pp": 900.0, "tg": 14.0, "stamp": "2026-11-16T14:45:00", "seconds": 60}],
                     "f", "160k") is None
        and ladder_basis_medians([{"family": "f", "leg": "strata", "window": "160k", "rc": 0,
                                   "tag": "ladder", "pp": 900.0, "tg": 9.0, "chars": 475000,
                                   "stamp": "2026-11-16T14:45:00", "seconds": 60}],
                                 "f", "160k", 475000) is None)
    # Гейт на сборку: разбор tasklist видит компиляторщик и не видит чужой процесс, ожидание
    # уважает потолок (иначе серия висит вечно), а пустой список означает «стенд чист».
    tl_busy = ('"nvcc.exe","123","Console","1","1 024 K"\r\n'
               '"cl.exe","124","Console","1","2 048 K"\r\n'
               '"python.exe","125","Console","1","3 072 K"')
    tl_idle = ('"python.exe","125","Console","1","3 072 K"\r\n'
               '"strata-q36.exe","126","Console","1","4 096 K"')
    checks["toolchain_detected"] = (parse_toolchain(tl_busy) == ["cl.exe x1", "nvcc.exe x1"]
                                    and parse_toolchain(tl_idle) == [])
    checks["toolchain_garbage_not_busy"] = parse_toolchain("мусор без кавычек\nImage Name\n") == []
    global toolchain_live
    saved_live = toolchain_live
    try:
        toolchain_live = lambda: ["nvcc.exe x2"]
        b, w = wait_toolchain(timeout_s=0, probe_s=1)
        checks["toolchain_wait_refuses"] = (b == ["nvcc.exe x2"] and w == 0)
        toolchain_live = lambda: []
        b2, w2 = wait_toolchain(timeout_s=0, probe_s=1)
        checks["toolchain_wait_idle"] = (b2 == [] and w2 == 0)
    finally:
        toolchain_live = saved_live
    # Окна компиляции дописываются ФАЙЛОМ (границы известны только по факту сборки), поэтому
    # контроль обязан доказывать три вещи: файл участвует в вердикте, битая строка не ломает
    # разбор и не меняет число окон, а без файла остаётся только базовое окно.
    global BUILD_WINDOWS_FILE
    saved_windows_file = BUILD_WINDOWS_FILE
    wf = PROF_DIR / "_selftest-build-windows.txt"
    try:
        wf.write_text("# комментарий\n"
                      f"{DIRTY_SLOTS[0][0]:%Y-%m-%dT%H:%M:%S}..{DIRTY_SLOTS[0][1]:%Y-%m-%dT%H:%M:%S}\n"
                      "мусорная строка\n2026-11-16T18:00:00..2026-11-16T18:30:00\n"
                      "2026-11-16T19:00:00..2026-11-16T18:00:00\n", encoding="utf-8")
        BUILD_WINDOWS_FILE = wf
        checks["windows_file_extends_dirty"] = (
            len(build_windows()) == 2
            and is_dirty({"stamp": "2026-11-16T18:15:00", "seconds": 60}) is True
            and is_suspect({"stamp": "2026-11-16T17:59:00", "seconds": 120}) is True
            and is_dirty({"stamp": "2026-11-16T19:15:00", "seconds": 60}) is False)
        checks["windows_str_names_all"] = (len(build_windows()) == 2
                                           and "18:00-18:30" in windows_str())
        BUILD_WINDOWS_FILE = PROF_DIR / "_selftest-missing-windows.txt"
        checks["windows_file_absent_is_base_only"] = (
            build_windows() == list(DIRTY_SLOTS)
            and is_dirty({"stamp": "2026-11-16T18:15:00", "seconds": 60}) is False)
    finally:
        BUILD_WINDOWS_FILE = saved_windows_file
        wf.unlink(missing_ok=True)
    # Сборка ноги задаётся окружением и штампуется в КАЖДОЙ записи: иначе контрольный замер
    # «старый движок против нового» (указание пользователя 16.11) смешал бы числа двух сборок
    # в одной медиане, а сводка не смогла бы доказать, на каком движке снята сетка.
    import io
    global STRATA_BUILD, BUILD_DIR_FILE
    saved_build = STRATA_BUILD
    try:
        os.environ["STRATA_BUILD_DIR"] = r"F:\tmp\sync1636-build-strata"
        checks["env_overrides_build"] = str(
            env_path("STRATA_BUILD_DIR", saved_build)) == r"F:\tmp\sync1636-build-strata"
        os.environ["STRATA_BUILD_DIR"] = "   "
        checks["env_blank_keeps_default"] = env_path("STRATA_BUILD_DIR", saved_build) == saved_build
        # Файл - второй носитель той же настройки: окружение старее файла, отсутствие файла
        # возвращает дефолт, а битая строка без «=» не должна влиять на разбор.
        os.environ.pop("STRATA_BUILD_DIR", None)
        saved_bdf, bdf = BUILD_DIR_FILE, PROF_DIR / "_selftest-build-dir.txt"
        try:
            BUILD_DIR_FILE = bdf
            bdf.write_text("# комментарий\nSTRATA=F:\\tmp\\build-F\n"
                           "llama = F:\\tmp\\llama-F  # пояснение\nБЕЗЗНАКА\n", encoding="utf-8")
            checks["file_sets_build_dir"] = str(
                env_path("STRATA_BUILD_DIR", saved_build, "STRATA")) == r"F:\tmp\build-F"
            checks["file_key_case_and_comment"] = str(
                env_path("LLAMA_BIN_DIR", saved_build, "LLAMA")) == r"F:\tmp\llama-F"
            os.environ["STRATA_BUILD_DIR"] = r"F:\tmp\build-ENV"
            checks["env_beats_file"] = str(
                env_path("STRATA_BUILD_DIR", saved_build, "STRATA")) == r"F:\tmp\build-ENV"
            os.environ.pop("STRATA_BUILD_DIR", None)
        finally:
            BUILD_DIR_FILE = saved_bdf
            bdf.unlink(missing_ok=True)
        checks["no_file_no_env_is_default"] = env_path(
            "STRATA_BUILD_DIR", saved_build, "STRATA") == saved_build
        set_strata_build(r"F:\tmp\build-B")
        # Штамп обязан идти от поднимаемого exe: правка одного каталога (без exe) не должна
        # рисовать в записи сборку, которой не мерили.
        STRATA_BUILD = pathlib.Path(r"F:\tmp\build-LIE")
        checks["stamp_follows_exe_not_variable"] = build_tag("strata") == "build-B"
        set_strata_build(r"F:\tmp\build-B")
        mix = [{"family": "f", "leg": "strata", "window": "160k", "rc": 0,
                "pp": 100.0, "tg": 10.0, "build": "build-A"},
               {"family": "f", "leg": "strata", "window": "160k", "rc": 0,
                "pp": 900.0, "tg": 14.0, "build": "build-B"},
               {"family": "f", "leg": "strata", "window": "160k", "rc": 0, "pp": 950.0, "tg": 15.0}]
        med = grid_medians(mix, "f", "160k") or {}
        # Точка без поля build - снимок прежнего дня, то есть ДРУГОЙ сборки: в медиану
        # текущей она не входит, но когда поля нет ни у одной строки, состав не меняется.
        checks["mixed_builds_not_averaged"] = med.get("pp") == 900.0 and med.get("n") == 1
        checks["legacy_rows_untouched"] = (
            (grid_medians([dict(r, build="") for r in mix], "f", "160k") or {}).get("n") == 3)
        lad = [dict(r, tag="ladder", chars=475000, seconds=60, stamp="2026-11-16T13:00:00",
                    prefill_ms=100.0, gen_ms=100.0, fill=0.9) for r in mix]
        basis = ladder_basis_medians(lad, "f", "160k", 475000) or {}
        checks["basis_needs_same_build"] = basis.get("pp") == 900.0 and basis.get("n") == 1
        rec_emit: dict = {"leg": "strata", "family": "f", "window": "160k"}
        emit(io.StringIO(), rec_emit, "")
        checks["emit_stamps_current_build"] = rec_emit.get("build") == "build-B"
        rec_emit["build"] = "build-A"
        emit(io.StringIO(), rec_emit, "")
        checks["emit_keeps_explicit_build"] = rec_emit.get("build") == "build-A"
    finally:
        set_strata_build(saved_build)
        os.environ.pop("STRATA_BUILD_DIR", None)
    art_t = PROF_DIR / "_selftest-dirty.jsonl"
    art_t.write_text("\n".join(json.dumps({
        "family": "f", "leg": "strata", "window": "160k", "rc": 0, "pp": pp, "tg": tg,
        "stamp": f"2026-11-16T{when}:00", "seconds": secs})
        for pp, tg, when, secs in ((900.0, 14.0, "14:45", 60), (1000.0, 15.0, "15:20", 60),
                                   (800.0, 12.0, "14:35", 600))) + "\n", encoding="utf-8")
    checks["dirty_dropped_by_read_records"] = [r["pp"] for r in read_records(art_t)] == [1000.0, 800.0]
    art_t.unlink()
    # Порог годности ступени обязан сниматься с меры рамки, а не с постоянной. Основание -
    # замер 16.11 15:04: базовая ступень heretic-q4km встала на tg 9,2 при константе 10,
    # тогда как та же пара осей 256|8 в рамке давала tg 13,9-14,4 при заполнении 0,85
    # против 0,953 у лесенки. Контроль парный: относительно рамки - годна, по константе - нет.
    base_recs = [
        {"family": "heretic-q4km", "leg": "strata", "window": "160k", "rc": 0,
         "pp": 912.2, "tg": 14.4},
        {"family": "heretic-q4km", "leg": "strata", "window": "160k", "rc": 0,
         "pp": 913.6, "tg": 14.1, "tag": "repeat"},
        {"family": "heretic-q4km", "leg": "strata", "window": "160k", "rc": 0,
         "pp": 971.5, "tg": 13.9, "tag": "tune"},
        {"family": "heretic-q4km", "leg": "llama", "window": "160k", "rc": 0,
         "pp": 781.2, "tg": 20.0},
        {"family": "heretic-q4km", "leg": "strata", "window": "128k", "rc": 0,
         "pp": 1009.5, "tg": 15.0},
        {"family": "heretic-q4km", "leg": "strata", "window": "160k", "rc": 1,
         "pp": 1.0, "tg": 1.0},
    ]
    fbm = grid_medians(base_recs, "heretic-q4km", "160k")
    checks["grid_medians_excludes_tune_otherleg_rc1"] = (fbm is not None and fbm["n"] == 2
                                                        and fbm["pp"] == 912.9)
    checks["grid_medians_empty_is_none"] = (grid_medians([], "heretic-q4km", "160k") is None
                                            and grid_medians(base_recs[2:3], "heretic-q4km",
                                                             "160k") is None)
    # Метка добора llama-ноги образует рамку наравне с repeat: без неё заполненная чистая клетка
    # выглядела бы пустой и её сняли бы второй раз заново (замер 15:28 - kat-q5km llama 64k, rc=0).
    retry_rec = {"family": "heretic-q4km", "leg": "strata", "window": "160k", "rc": 0,
                 "pp": 900.0, "tg": 14.0, "tag": "retry-llama"}
    checks["grid_tags_include_retry_llama"] = (
        "retry-llama" in GRID_TAGS and "ladder" not in GRID_TAGS
        and (grid_medians(base_recs[:1] + [retry_rec], "heretic-q4km", "160k") or {"n": 0})["n"] == 2)
    floors = rung_floors(fbm["pp"], fbm["tg"])
    checks["rung_floors_are_half_of_frame"] = (abs(floors[0] - fbm["pp"] * REL_FRACTION) < 0.2
                                               and abs(floors[1] - fbm["tg"] * REL_FRACTION) < 0.2)
    checks["rung_floors_pp_keeps_sanity_floor"] = rung_floors(300.0, 40.0)[0] == MIN_PP
    checks["basis_passes_relative_fails_absolute"] = (
        step_verdict(891.1, 9.2, 341.5, floors[0], floors[1])[0] is True
        and step_verdict(891.1, 9.2, 341.5)[0] is False
        and "10" in step_verdict(891.1, 9.2, 341.5)[1])
    # Базовая ступень из артефакта: только та же плотность промпта, иначе переснимать её -
    # нарушить запрет плана на повторный съём закрытой клетки.
    lad = [{"family": "heretic-q4km", "leg": "strata", "window": "160k", "rc": 0, "tag": "ladder",
            "pp": 902.4, "tg": 8.8, "prefill_ms": 172947, "gen_ms": 29196, "fill": 0.953,
            "point": {"chars": 475000}},
           {"family": "heretic-q4km", "leg": "strata", "window": "160k", "rc": 0, "tag": "ladder",
            "pp": 879.8, "tg": 9.6, "prefill_ms": 177383, "gen_ms": 26774, "fill": 0.953,
            "chars": 475000},
           {"family": "heretic-q4km", "leg": "strata", "window": "160k", "rc": 2, "tag": "ladder",
            "pp": 1.0, "tg": 1.0, "chars": 475000}]
    lb = ladder_basis_medians(lad, "heretic-q4km", "160k", 475000)
    checks["basis_reuse_pair_only_rc0"] = (lb is not None and lb["n"] == 2 and lb["tg"] == 9.2
                                          and 200.0 < (lb["hot_s"] or 0.0) < 210.0)
    checks["basis_reuse_rejects_other_chars"] = (ladder_basis_medians(lad, "heretic-q4km", "160k",
                                                                     440000) is None
                                                 and ladder_basis_medians([], "heretic-q4km",
                                                                          "160k", 475000) is None)
    bad = {k: v for k, v in checks.items() if v is not True}
    print("selftest:", "ok" if not bad else "FAIL", "|", "; ".join(
        f"{k}={v}" for k, v in checks.items()))
    return 0 if not bad else 1


def port_free_port_probe() -> bool:
    """Контроль зонда порта: на заведомо занятом порту port_free обязан вернуть False."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        s.listen(1)
        return port_free(s.getsockname()[1])


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--make", nargs="?", const=",".join(FAMILIES), metavar="fams")
    ap.add_argument("--run", dest="families", metavar="fams", help="семейства через запятую")
    ap.add_argument("--report", nargs="?", const="", metavar="jsonl",
                    help="свод по артефакту (по умолчанию - сегодняшний)")
    ap.add_argument("--reparse", nargs="?", const="", metavar="jsonl",
                    help="переснять pp/tg ноги llama из сохранённых логов исправленным разбором")
    ap.add_argument("--legs", default="strata,llama")
    ap.add_argument("--windows", default=",".join(WINDOWS))
    ap.add_argument("--tag", default="", metavar="метка",
                    help="поле tag в записях артефакта (retry-tokfix, repeat, tune, ladder)")
    ap.add_argument("--reps", type=int, default=1, metavar="N",
                    help="замерить каждую точку N раз: в артефакт - N записей с rep, в своде - медиана")
    ap.add_argument("--max-minutes", type=float, default=0.0, metavar="мин",
                    help="wall-clock предохранитель точки (0 - выключен): нога Страты мерится с "
                         "загрузкой, llama - только горячий запрос")
    ap.add_argument("--keep-going", action="store_true")
    ap.add_argument("--tune", action="store_true",
                    help="шаг 3: свип комбинаций на максимальном окне (ноги - по --legs)")
    ap.add_argument("--tune-combos", default="256|4,512|4,128|4,256|8,256|1",
                    metavar="att|super[|reserve],...",
                    help="решётка осей Страты для --tune: --att-mb и STRATA_Q36_SUPER_CHUNK")
    ap.add_argument("--tune-ncmoe", default="0,3,-3", metavar="сдвиги",
                    help="смещения --n-cpu-moe относительно табличного (нога llama в --tune)")
    ap.add_argument("--ladder", action="store_true",
                    help="шаг 4: лесенка вверх ногой Страты, стоп на первом нарушении годности")
    ap.add_argument("--ladder-start", default="160k", metavar="окно",
                    help="окно, от которого идём вверх (верх рамки 16.11)")
    ap.add_argument("--ladder-step", type=int, default=10240, metavar="токенов",
                    help="шаг ступени, кратный 1024 (10240 = 10k, 5120 = 5k)")
    ap.add_argument("--ladder-limit", type=int, default=8, metavar="N",
                    help="ступеней НАД --ladder-start (серия снимает и базовую - всего N+1 точек)")
    ap.add_argument("--min-pp", type=float, default=MIN_PP, metavar="pp",
                    help="порог годности ступени по pp (замер 160k в рамке - ~900)")
    ap.add_argument("--min-tg", type=float, default=MIN_TG, metavar="tg",
                    help="порог по tg для ОТБОРА комбинаций подбора (у лесенки порог "
                         "относительный к рамке - см. --ladder-fraction)")
    ap.add_argument("--ladder-fraction", type=float, default=REL_FRACTION, metavar="доля",
                    help="доля медианы рамки на базовом окне, ниже которой ступень не годна "
                         "по pp и по tg (план: «pp не ниже половины от 160k»)")
    ap.add_argument("--rerun-basis", action="store_true",
                    help="переснять базовую ступень лесенки, даже если она уже есть в артефакте")
    ap.add_argument("--skip-covered", action="store_true",
                    help="не переснимать клетки рамки, уже закрытые чистой меркой той же сборки "
                         "в артефакте дня (запрет плана на повторный съём); точка с числом мерок "
                         "меньше --reps закрытой не считается")
    ap.add_argument("--max-hot-minutes", type=float, default=MAX_HOT_S / 60.0, metavar="мин",
                    help="потолок ГОРЯЧЕГО времени ступени (prefill+gen, без загрузки модели)")
    ap.add_argument("--selftest", action="store_true")
    return ap


def main() -> int:
    a = parser().parse_args()
    if a.selftest:
        return selftest()
    if a.plan:
        return plan()
    if a.make:
        PROF_DIR.mkdir(parents=True, exist_ok=True)
        n = 0
        for fam in [f.strip() for f in a.make.split(",") if f.strip()]:
            for win in WINDOWS:
                p = write_profile(fam, win)
                n += 1
                print(f"  {p.name}")
        print(f"профилей собрано: {n} в {PROF_DIR}")
        return 0
    if a.report is not None:
        path = pathlib.Path(a.report) if a.report else SESSION / f"grid16-{dt.date.today():%Y-%m-%d}.jsonl"
        if not path.is_file():
            print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет артефакта {path}")
            return 2
        return report(read_records(path))
    if a.reparse is not None:
        return reparse(a)
    if a.tune or a.ladder:
        if not a.families:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: --tune и --ladder требуют --run <семейство>")
            return 2
        return run_tune(a) if a.tune else run_ladder(a)
    if a.families:
        return run_series(a)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
