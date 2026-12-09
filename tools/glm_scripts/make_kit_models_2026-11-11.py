#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сборка kit\\models.json: геометрия - из снимка заголовков, строки окон - из первичника.

Носитель чисел:
  * geom - E:\\tmp\\geom2-all.json (снимок 10.11, python harness\\kit\\gguf_meta.py --gguf ...
    по четырём файлам на D:); блок bpw_* в реестр не идёт, он остаётся в снимке;
  * окна - glm/2026-11-11_session/models-evidence-2026-11-11.md (63 строки «окно/pp/tg/
    параметры/файл:строка»), ссылки - glm/2026-11-11_session/hf-links-2026-11-11.md (5 URL
    подтверждены API Hugging Face побайтово по размеру).

В файле реестра нет ни одного пути стенда (D:\\, F:\\, C:\\Users) - это мера переносимости п. 4.5.
"""

from __future__ import annotations

import json
import pathlib
import sys

SNAPSHOT = pathlib.Path(r"E:\tmp\geom2-all.json")
OUT = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\kit\models.json")

# короткое имя -> (имя файла, геометрия в снимке ищется по суффиксу имени)
GEOM_KEYS = {"kat": "KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf",
             "hauhaucs": "Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf",
             "heretic": "Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf",
             "ud": "Qwen3.6-35B-A3B-UD-IQ3_S.gguf"}

# Имя файла в реестре = имя ТОГО файла, что стоял в прогоне, а не того, что лежит на HF:
# у kat_q5_ssm они различаются (перупаковка), и поиск модели идёт по имени.
FILE_NAMES = {"llmfan_q5": "Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-Q5_K_S.gguf",
              "kat_q5_ssm": "KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-Q5_K_S-ssm-q8.gguf"}

HF = {
    "kat": ("mradermacher/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED-i1-GGUF",
            "https://huggingface.co/mradermacher/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED-i1-GGUF"
            "/resolve/main/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf",
            "3db4507e8c2336e5444dbdb56da7fed45a7597f10c0f53299b998d1f5bba280a", 19179522752),
    "hauhaucs": ("HauhauCS/Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive",
                 "https://huggingface.co/HauhauCS/Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive"
                 "/resolve/main/Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf",
                 "c26708a77a26d6c0416502832a200de4135e91af8279b5e93c67fe4e4e081aae", 18728777856),
    "heretic": ("llmfan46/Qwen3.6-35B-A3B-uncensored-heretic-GGUF",
                "https://huggingface.co/llmfan46/Qwen3.6-35B-A3B-uncensored-heretic-GGUF"
                "/resolve/main/Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf",
                "b82f9f2155eb9c07139d48cc3a37880cf9d0edcca345ef6ad829b62941ccbb82", 21233608512),
    "llmfan_q5": ("llmfan46/Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-GGUF",
                  "https://huggingface.co/llmfan46/Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP"
                  "-Preserved-GGUF/resolve/main/Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP"
                  "-Preserved-Q5_K_S.gguf",
                  "137ea38c8d8761443dce77dd63ced173d6c18c1b3c88a6e836957c266191531a", 24598656160),
    "ud": ("unsloth/Qwen3.6-35B-A3B-MTP-GGUF",
           "https://huggingface.co/unsloth/Qwen3.6-35B-A3B-MTP-GGUF/resolve/main"
           "/Qwen3.6-35B-A3B-UD-IQ3_S.gguf",
           "ab639a7f330f96c47d3e6c2dd2d6445182e7b763e17e6048dc850a71bbc9f27f", 15346432288),
    # Файл перупакован нами: на HF его нет ни в одном из 70 просмотренных репозиториев,
     # поэтому ссылка ведёт на вес-источник, а не на тот файл, что стоял в прогоне.
    "kat_q5_ssm": ("mradermacher/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED-i1-GGUF",
                   "https://huggingface.co/mradermacher/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED"
                   "-i1-GGUF/resolve/main/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-Q5_K_S.gguf",
                   None, 24563755712),
}

AUD = "docs/measurements/vram-audit-ncmoe-2026-11-09.md"
G7 = "docs/measurements/grid-2026-11-07.md"
G8 = "docs/measurements/grid-2026-11-08.md"
G10 = "docs/measurements/grid-2026-11-10.md"

# Строки канонической сетки: по (модель, движок, окно) ровно одна - та, на которой стоит
# рабочий профиль. Варианты (ncmoe 30 против 32, super N=8) лежат в variants и в раскладку
# окна не лезут: measured_max обязан быть детерминирован.
ROWS: dict[str, list[dict]] = {
    "kat": [
        {"window": 65536, "engine": "strata", "pp": 1504.0, "tg": 18.1, "att_mb": 64,
         "reserve_mib": 512, "super_chunk": 4, "src": f"{G7}:10"},
        {"window": 81920, "engine": "strata", "pp": 1253.6, "tg": 16.6, "att_mb": 64,
         "reserve_mib": 768, "super_chunk": 4, "src": f"{G7}:11",
         "note": "снят на --mtp 2, поэтому неканонический профиль окна"},
        {"window": 98304, "engine": "strata", "pp": 1308.9, "tg": 15.3, "att_mb": 256,
         "reserve_mib": 512, "super_chunk": 4, "src": f"{G7}:12"},
        {"window": 131072, "engine": "strata", "pp": 1091.9, "tg": 14.6, "att_mb": 256,
         "reserve_mib": 512, "super_chunk": 4, "src": f"{G7}:13"},
        {"window": 163840, "engine": "strata", "pp": 959.9, "tg": 13.6, "att_mb": 256,
         "reserve_mib": 512, "super_chunk": 4, "src": f"{G7}:14"},
        {"window": 65536, "engine": "llama", "pp": 1050.5, "tg": 24.2, "ncmoe": 28,
         "src": f"{G7}:49"},
        {"window": 81920, "engine": "llama", "pp": 1025.1, "tg": 24.3, "ncmoe": 28,
         "src": f"{G7}:50"},
        {"window": 98304, "engine": "llama", "pp": 941.18, "tg": 20.53, "ncmoe": 32,
         "vram_max_mib": 6585, "src": f"{AUD}:65"},
        {"window": 131072, "engine": "llama", "pp": 866.55, "tg": 18.77, "ncmoe": 32,
         "vram_max_mib": 6564, "src": f"{AUD}:73"},
        {"window": 163840, "engine": "llama", "pp": None, "tg": None, "ncmoe": None,
         "src": f"{G8}:230", "note": "на 8 ГиБ окно не поднималось"},
    ],
    "hauhaucs": [
        {"window": 65536, "engine": "strata", "pp": 1499.1, "tg": 17.2, "att_mb": 256,
         "reserve_mib": 768, "super_chunk": 4, "src": f"{G8}:269"},
        {"window": 81920, "engine": "strata", "pp": 1089.6, "tg": 17.5, "att_mb": 256,
         "reserve_mib": 768, "super_chunk": 4, "src": f"{G10}:54"},
        {"window": 98304, "engine": "strata", "pp": 1303.5, "tg": 14.2, "att_mb": 256,
         "reserve_mib": 768, "super_chunk": 4, "src": f"{G8}:270"},
        {"window": 131072, "engine": "strata", "pp": 907.1, "tg": 14.1, "att_mb": 256,
         "reserve_mib": 1024, "super_chunk": 4, "src": f"{G10}:54"},
        {"window": 163840, "engine": "strata", "pp": 985.5, "tg": 12.4, "att_mb": 256,
         "reserve_mib": 1024, "super_chunk": 4, "src": f"{G8}:271"},
        {"window": 98304, "engine": "llama", "pp": 936.40, "tg": 20.74, "ncmoe": 32,
         "vram_max_mib": 6637, "src": f"{AUD}:66"},
        {"window": 131072, "engine": "llama", "pp": 876.99, "tg": 19.34, "ncmoe": 32,
         "vram_max_mib": 6835, "src": f"{AUD}:74"},
        {"window": 163840, "engine": "llama", "pp": 830.0, "tg": 17.9, "ncmoe": 33,
         "src": f"{G10}:57"},
    ],
    "heretic": [
        {"window": 65536, "engine": "strata", "pp": 1338.8, "tg": 16.6, "att_mb": 256,
         "reserve_mib": 768, "super_chunk": 4, "src": f"{G10}:53"},
        {"window": 81920, "engine": "strata", "pp": 1225.0, "tg": 17.0, "att_mb": 256,
         "reserve_mib": 768, "super_chunk": 4, "src": f"{G10}:53"},
        {"window": 98304, "engine": "strata", "pp": 1178.0, "tg": 16.6, "att_mb": 256,
         "reserve_mib": 768, "super_chunk": 4, "src": f"{G10}:53"},
        {"window": 131072, "engine": "strata", "pp": 1005.0, "tg": 14.8, "att_mb": 256,
         "reserve_mib": 1024, "super_chunk": 4, "src": f"{G10}:53"},
        {"window": 163840, "engine": "strata", "pp": 914.0, "tg": 13.9, "att_mb": 256,
         "reserve_mib": 1024, "super_chunk": 4, "src": f"{G10}:53"},
        {"window": 180224, "engine": "strata", "pp": 942.0, "tg": 14.1, "att_mb": 256,
         "reserve_mib": 1024, "src": f"{G8}:557", "note": "вне лесенки комплекта, потолок стенда"},
        {"window": 196608, "engine": "strata", "pp": 940.7, "tg": 13.9, "att_mb": 256,
         "reserve_mib": 1024, "src": f"{G8}:225", "note": "вне лесенки комплекта"},
        {"window": 98304, "engine": "llama", "pp": 843.41, "tg": 19.81, "ncmoe": 33,
         "vram_max_mib": 6985, "src": f"{AUD}:32"},
        {"window": 112640, "engine": "llama", "pp": 817.48, "tg": 18.70, "ncmoe": 33,
         "vram_max_mib": 7127, "src": f"{AUD}:43", "note": "110k - между ступенями лесенки"},
        {"window": 124928, "engine": "llama", "pp": 796.85, "tg": 17.78, "ncmoe": 33,
         "vram_max_mib": 7242, "src": f"{AUD}:44", "note": "122k"},
        {"window": 131072, "engine": "llama", "pp": 792.7, "tg": 18.9, "ncmoe": 33,
         "src": f"{G10}:56"},
        {"window": 163840, "engine": "llama", "pp": 766.4, "tg": 17.9, "ncmoe": 33,
         "src": f"{G10}:56"},
    ],
    "ud": [
        {"window": 65536, "engine": "strata", "pp": 1240.3, "tg": 14.7, "att_mb": 256,
         "reserve_mib": 768, "super_chunk": 4, "src": f"{G10}:52"},
        {"window": 81920, "engine": "strata", "pp": 1153.9, "tg": 15.5, "att_mb": 64,
         "reserve_mib": 512, "super_chunk": 4, "src": f"{G10}:52"},
        {"window": 98304, "engine": "strata", "pp": 1099.8, "tg": 14.2, "att_mb": 256,
         "reserve_mib": 768, "super_chunk": 4, "src": f"{G10}:52"},
        {"window": 131072, "engine": "strata", "pp": 945.1, "tg": 13.3, "att_mb": 256,
         "reserve_mib": 1024, "super_chunk": 4, "src": f"{G10}:52"},
        {"window": 163840, "engine": "strata", "pp": 869.7, "tg": 12.5, "att_mb": 256,
         "reserve_mib": 1024, "super_chunk": 4, "src": f"{G10}:52"},
        {"window": 65536, "engine": "llama", "pp": 1113.8, "tg": 17.2, "ncmoe": 33,
         "src": f"{G10}:55"},
        {"window": 81920, "engine": "llama", "pp": 1083.4, "tg": 17.0, "ncmoe": 33,
         "src": f"{G10}:55"},
        {"window": 98304, "engine": "llama", "pp": 1052.6, "tg": 16.5, "ncmoe": 33,
         "src": f"{G10}:55"},
        {"window": 131072, "engine": "llama", "pp": 973.1, "tg": 16.6, "ncmoe": 33,
         "src": f"{G10}:55"},
        {"window": 163840, "engine": "llama", "pp": 937.9, "tg": 16.5, "ncmoe": 33,
         "src": f"{G10}:55"},
    ],
    "llmfan_q5": [
        {"window": 98304, "engine": "llama", "pp": 678.73, "tg": 18.04, "ncmoe": 33,
         "vram_max_mib": 7216, "src": f"{AUD}:20"},
        {"window": 131072, "engine": "llama", "pp": 660.5, "tg": 16.4, "ncmoe": 32,
         "src": "harness/reports/profiles.md:205"},
        {"window": 163840, "engine": "llama", "pp": 279.1, "tg": 16.68, "ncmoe": 32,
         "src": f"{G8}:555", "note": "на -ub 2048; pp в 3 раза ниже соседних окон"},
    ],
    "kat_q5_ssm": [
        {"window": 32768, "engine": "strata", "pp": 123.1, "tg": 11.34,
         "src": f"{G8}:202", "note": "сток Страты, KV fp32: потолок 32k, не рабочее окно"},
        {"window": 98304, "engine": "llama", "pp": 704.4, "tg": 20.08, "ncmoe": 32,
         "src": "harness/reports/profiles.md:127",
         "note": "снято с копии файла на HDD; прогоны 128k с HDD признаны недействительными "
                 "(таймаут чтения 19 ГиБ) - к копии на SSD строка неприменима без пересъёмки"},
    ],
}

VARIANTS: dict[str, list[dict]] = {
    "kat": [{"window": 98304, "engine": "llama", "pp": 769.56, "ncmoe": 30, "vram_max_mib": 7412,
             "src": f"{AUD}:16", "note": "запас 780 МиБ - ниже 1 ГиБ, правило окна рекомендует 32"},
            {"window": 131072, "engine": "llama", "pp": 900.33, "ncmoe": 30, "vram_max_mib": 7376,
             "src": f"{AUD}:72", "note": "запас 816 МиБ"},
            {"window": 98304, "engine": "strata", "pp": 1328.9, "super_chunk": 8,
             "src": "harness/reports/profiles.md:350", "note": "решение «не берём»: tg разбросан"}],
    "heretic": [{"window": 98304, "engine": "llama", "pp": 60.65, "ncmoe": 30,
                 "vram_max_mib": 7738, "src": f"{AUD}:29", "note": "обвал: 454 МиБ запаса"},
                {"window": 98304, "engine": "llama", "pp": 794.44, "ncmoe": 31,
                 "vram_max_mib": 7867, "src": f"{AUD}:30", "note": "здоров при запасе 325 МиБ - "
                                                                 "правило «запас < 500 = обвал» не строго"},
                {"window": 98304, "engine": "llama", "pp": 858.10, "ncmoe": 32,
                 "vram_max_mib": 7548, "src": f"{AUD}:31", "note": "максимум pp при запасе 644 МиБ"}],
    "hauhaucs": [{"window": 98304, "engine": "llama", "pp": 973.37, "ncmoe": 30,
                  "vram_max_mib": 7405, "src": f"{AUD}:17", "note": "запас 787 МиБ"}],
    "llmfan_q5": [{"window": 98304, "engine": "llama", "pp": 59.19, "ncmoe": 30,
                   "src": f"{G8}:107", "note": "обвал подтверждён остановкой прогона"}],
}

NOTES = {
    "kat": "быстрая линия: 1504 pp на 64k в Страте, потолок llama на 8 ГиБ - 128k",
    "hauhaucs": "общая модель семейства, тот же маршрут что у KAT, 40 блоков вместо 41",
    "heretic": "Q4_K_M: требует ncmoe 33 (при 30 на 96k измерен обвал pp 60.65); единственный "
               "файл, у которого замерены окна выше лесенки (176k/192k в Страте)",
    "ud": "IQ3_S: самая лёгкая линия (эксперты 12,29 ГиБ), 41 слой, из них 39 IQ2_S",
    "llmfan_q5": "Q5_K_S в Страте на рабочих окнах не снята ни разу - дыра, а не отсутствие "
                 "профиля",
    "kat_q5_ssm": "перупаковка: 60 тензоров ssm_alpha/beta переписаны Q5_K -> Q8_0, остальные "
                  "693 скопированы байт в байт; файла с таким именем на HF нет",
}


def load_geoms() -> dict:
    if not SNAPSHOT.is_file():
        sys.exit(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет снимка геометрий {SNAPSHOT} - "
                 f"реестр без измеренной геометрии не собирается")
    raw = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    items = raw if isinstance(raw, list) else list(raw.values())
    out = {}
    for it in items:
        g = it.get("geometry") or it
        name = str(g.get("file", "")).replace("\\", "/").rsplit("/", 1)[-1]
        out[name] = g
    return out


def geom_block(g: dict) -> dict:
    keep = ("arch", "quant", "block_count", "kv_layers", "linear_layers", "head_count",
            "head_kv", "key_length", "value_length", "full_attention_interval",
            "expert_count", "expert_used", "context_length", "tensors",
            "expert_gib", "dense_gib", "gdn_mib_total", "kv_bytes_per_token",
            "expert_bytes_by_layer", "expert_types")
    b = {k: g[k] for k in keep if k in g}
    b["file"] = str(g["file"]).replace("\\", "/").rsplit("/", 1)[-1]
    b["src"] = "снимок заголовка GGUF: python harness/kit/gguf_meta.py --gguf <файл> " \
               "(10.11.2026, артефакт glm/2026-11-11_session/geom2-all.json)"
    return b


def main() -> int:
    geoms = load_geoms()
    models = []
    for short, rows in ROWS.items():
        repo, url, sha, size = HF[short]
        entry = {"gguf": GEOM_KEYS.get(short) or FILE_NAMES[short], "short": short,
                 "quant": geoms[GEOM_KEYS[short]]["quant"] if short in GEOM_KEYS else None,
                 "hf_repo": repo, "hf_url": url, "hf_verified": "HEAD 200 + точное совпадение "
                                                                "размера с деревом репозитория "
                                                                "(API Hugging Face, 11.11.2026)",
                 "bytes_on_disk": size, "note": NOTES[short],
                 "windows": rows}
        if sha:
            entry["sha256"] = sha
        if short in GEOM_KEYS:
            entry["geom"] = geom_block(geoms[GEOM_KEYS[short]])
        if short in VARIANTS:
            entry["variants"] = VARIANTS[short]
        models.append(entry)

    payload = {"generated_by": "glm/scripts/make_kit_models_2026-11-11.py",
               "date": "2026-11-11",
               "source_of_numbers": {
                   "windows": "glm/2026-11-11_session/models-evidence-2026-11-11.md (63 строки)",
                   "hf_links": "glm/2026-11-11_session/hf-links-2026-11-11.md (5 URL через API)",
                   "geometry": "снимки заголовков GGUF, harness/kit/gguf_meta.py",
                   "vram_remainder": AUD},
               "rule": "по (модель, движок, окно) одна каноническая строка; варианты - в variants",
               "models": models}
    text = json.dumps(payload, ensure_ascii=False, indent=1)
    for bad in ("D:\\", "F:\\", "C:\\Users", "E:\\"):
        if bad.lower() in text.lower():
            sys.exit(f"ОТКАЗ: в реестре комплекта остался путь стенда {bad}")
    OUT.write_text(text + "\n", encoding="utf-8")
    print(f"записано {OUT}: моделей {len(models)}, строк окон "
          f"{sum(len(m['windows']) for m in models)}, байт {len(text) + 1}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
