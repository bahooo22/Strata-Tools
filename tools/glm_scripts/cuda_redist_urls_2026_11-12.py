#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Точные redist-URL для CI-установки CUDA: версия компонента, имя оконного архива и размер.
Структура индекса известна из прошлой мерки: компоненты - ВЕРХНИЕ ключи redistrib_<ver>.json,
обёртки "components" нет; у компонента ключи name/license/version/<arch>, где arch даёт
{pc, subversion, filename, size}. Печатает готовый список curl-строк для workflow.

Запуск: python -X utf8 cuda_redist_urls_2026_11-12.py 13.3.1
Код возврата: 0 - все нужные компоненты с окном найдены; 1 - хоть одного нет.
"""
import json
import sys
import urllib.request

NEED = ["cuda_crt", "cuda_cudart", "cuda_nvcc", "cuda_nvrtc", "cuda_cuobjdump",
        "libcublas", "libnvvm", "cccl", "visual_studio_integration", "cuda_profiler_api",
        "libnvjitlink"]

ver = sys.argv[1] if len(sys.argv) > 1 else "13.3.1"
url = f"https://developer.download.nvidia.com/compute/cuda/redist/redistrib_{ver}.json"
req = urllib.request.Request(url, headers={"User-Agent": "curl/8.13.0"})
with urllib.request.urlopen(req, timeout=60) as r:
    d = json.loads(r.read().decode("utf-8"))

print(f"вершина={ver} release_date={d.get('release_date')} label={d.get('release_label')}")
base = "https://developer.download.nvidia.com/compute/cuda/redist"
missing = []
total = 0
for name in NEED:
    c = d.get(name)
    if not c:
        print(f"  НЕТ КОМПОНЕНТА {name}")
        missing.append(name)
        continue
    w = c.get("windows-x86_64")
    if not w:
        print(f"  {name}: вер={c.get('version')} - ОКОННОЙ сборки нет вовсе")
        missing.append(name)
        continue
    fn = w["relative_path"]
    size = int(w.get("size", 0) or 0)
    total += size
    print(f"  {name:26s} ver={str(c['version']):16s} size={size/1048576:8.1f} MiB")
    print(f"      {base}/{fn}")
    print(f"      sha256={w.get('sha256')}")
print(f"итого скачивание: {total/1073741824:.2f} ГиБ, компонентов без окна: {len(missing)}")
if missing:
    print("ОТКАЗ: список неполон - CI не соберётся по этим URL")
    sys.exit(1)
