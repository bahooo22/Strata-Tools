#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Мерка по первичнику NVIDIA: какие redist-компоненты CUDA есть для windows-x86_64 и как
зовутся их архивы. Нужна потому, что CI-установка тулчейна обязана ссылаться на точные
имена файлов: угаданный номер версии даёт 404 посреди прогона, а «похожий URL» из чужого
workflow апстрима может быть уже устаревшим.

Снимается СЫРОЙ JSON (redistrib_<ver>.json), а не пересказ страницы: WebFetch пересказывает
JSON моделью, и номер версии в таком пересказе ненадёжен.

Запуск: python -X utf8 cuda_redist_probe_2026_11-12.py [вершина ...]
Коды возврата: 0 - все запрошенные вершины прочитаны; 1 - хотя бы одна не прочитана.
"""
import json
import sys
import urllib.error
import urllib.request

WANT = ("cuobjdump", "cuda_nvcc", "cuda_crt", "cuda_cudart", "libcublas", "libnvvm",
        "cuda_nvrtc", "cccl", "cuda_cccl", "nvdisasm", "visual_studio_integration",
        "cuda_profiler_api", "libcupti", "nvtx")

VERSIONS = sys.argv[1:] or ["13.4.59", "13.3.1", "12.8.1"]


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "curl/8.13.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.status, r.read()


rc_all = 0
for ver in VERSIONS:
    url = f"https://developer.download.nvidia.com/compute/cuda/redist/redistrib_{ver}.json"
    try:
        status, raw = fetch(url)
    except urllib.error.HTTPError as e:
        print(f"{ver}: HTTP {e.code} - индекс не прочитан ({url})")
        rc_all = 1
        continue
    except Exception as e:  # noqa: BLE001
        print(f"{ver}: ошибка сети {type(e).__name__}: {e}")
        rc_all = 1
        continue
    d = json.loads(raw.decode("utf-8"))
    comps = d.get("components", {})
    print(f"=== {ver}: status={status}, байт={len(raw)}, компонентов={len(comps)}, "
          f"label={d.get('label')}, release_date={d.get('release_date')} ===")
    for name in WANT:
        c = comps.get(name)
        if not c:
            continue
        f = c.get("linux-x86_64")
        w = c.get("windows-x86_64")
        print(f"  {name:28s} version={c.get('version')}")
        if w:
            print(f"      win: {w.get('filename')}")
        if f:
            print(f"      lin: {f.get('filename')}")
    missing = [n for n in ("cuobjdump",) if n not in comps]
    if missing:
        print(f"  ВНИМАНИЕ: нет компонента {missing} - чем тогда мерить cubin в CI?")
        print("  все имена компонентов:", ", ".join(sorted(comps)))
print("rc=", rc_all)
sys.exit(rc_all)
