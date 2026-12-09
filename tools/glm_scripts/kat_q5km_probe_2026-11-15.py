#!/usr/bin/env python3
"""Разведка перед перепаковкой KAT Q5_K_M и huihui q5_k_m (15.11 вечер).

Четыре части в одном прогоне, потому что вывод нужен одним столом:

  1. две копии `…i1-Q5_K_S-ssm-q8.gguf` (D: и G:) - сличение фактического размера на диске с
     `general.size`/смещением данных из ЗАГОЛОВКА и вердикт существующей меры годности. Копии
     различаются байтами, поэтому вопрос «какую удалять» решается замером, а не памятью.
  2. точный размер `…i1-Q5_K_M.gguf` в репозитории mradermacher (API, без тела) - по нему
     считается место.
  3. префикс 32 МиБ того же файла Range-запросом -> прогон по нему той же меры: вердикт и роли
     `ssm_*` известны до конца загрузки.
  4. свободное место на C:/D:/E:/G: этой минутой.

Внешних запусков две: `huihui_vs_kat_fit_2026-11-15.py` (позиционный аргумент) как единственная
точка истины по гейтам - вердикты здесь не пересчитываются.
"""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
FIT = GLM / "scripts/huihui_vs_kat_fit_2026-11-15.py"
_spec = importlib.util.spec_from_file_location(
    "qm", str(GLM / "scripts/quant_matrix_2026-11-09.py"))   # имя с дефисами - только так
qm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(qm)                                  # G.parse - чтение заголовка

REPO = "mradermacher/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED-i1-GGUF"
Q5KM = "KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-Q5_K_M.gguf"
COPIES = [
    r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-Q5_K_S-ssm-q8.gguf",
    r"G:\Strata+Llama\Models\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-Q5_K_S-ssm-q8.gguf",
]
PREFIX_DIR = pathlib.Path(r"E:\tmp\huihui_probe\prefixes")
UA = {"User-Agent": "strata-fit-probe/1.0"}
GIB = 1024 ** 3


def header_truth(path: str) -> dict:
    """Что обещает заголовок против того, что лежит на диске."""
    ver, nt, nk, md, ts, data_start, fsz, align = qm.G.parse(path)
    # sizes_from_offsets заполняет t["bytes"] по разностям смещений и сам печатает расхождение
    sum_ok = qm.G.sizes_from_offsets(ts, data_start, fsz, path)
    last_end = max((t["off"] + t["bytes"] for t in ts), default=0)
    return {"on_disk": fsz, "sum_ok": sum_ok, "tensors": nt, "data_start": data_start,
            "last_tensor_end": last_end, "align": align,
            "n_ssm": sum(1 for t in ts if t["name"].startswith(("blk.",)) and
                         (".ssm_alpha." in t["name"] or ".ssm_beta." in t["name"])),
            "nextn": sum(1 for t in ts if "nextn" in t["name"]),
            "blocks": md.get("qwen35moe.block_count"),
            "nextn_layers": md.get("qwen35moe.nextn_predict_layers"),
            "file_type": md.get("general.file_type"),
            "tmpl_len": len(md.get("tokenizer.chat_template") or ""),
            "imatrix": bool(md.get("quantize.imatrix.file"))}


def run_fit(target: str) -> int:
    print(f"\n$ python -X utf8 {FIT.name} {target}")
    return subprocess.run([sys.executable, "-X", "utf8", str(FIT), target]).returncode


def api_size(name: str) -> tuple[int | None, list[str]]:
    url = f"https://huggingface.co/api/models/{REPO}?blobs=true"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        doc = json.loads(r.read().decode("utf-8"))
    rows = [s for s in doc.get("siblings", []) if s.get("rfilename", "").endswith(".gguf")]
    for s in rows:
        if s["rfilename"] == name:
            return s.get("size") or s.get("blobSize"), [x["rfilename"] for x in rows]
    return None, [x["rfilename"] for x in rows]


def fetch_prefix(name: str, nbytes: int = 32 * 1024 * 1024) -> pathlib.Path:
    PREFIX_DIR.mkdir(parents=True, exist_ok=True)
    out = PREFIX_DIR / f"{name}.prefix"
    if out.is_file() and out.stat().st_size == nbytes:
        print(f"префикс уже лежит: {out} ({out.stat().st_size:,} Б)")
        return out
    url = f"https://huggingface.co/{REPO}/resolve/main/{name}"
    req = urllib.request.Request(url, headers={**UA, "Range": f"bytes=0-{nbytes - 1}"})
    tmp = out.with_suffix(".part")
    got = 0
    with urllib.request.urlopen(req, timeout=180) as r, open(tmp, "wb") as fh:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            fh.write(chunk)
            got += len(chunk)
            if got % (8 << 20) < (1 << 20):
                print(f"    скачано {got:,} Б")
    tmp.replace(out)
    print(f"префикс: {out} ({got:,} Б)")
    return out


def main() -> int:
    rc = 0
    print("=== 1. две копии -ssm-q8: заголовок против диска")
    base = None
    for p in COPIES:
        if not os.path.exists(p):
            print(f"[НЕТ ФАЙЛА] {p}")
            rc = 1
            continue
        h = header_truth(p)
        tail = h["on_disk"] - (h["data_start"] + h["last_tensor_end"])
        print(f"{p}\n    на диске={h['on_disk']:,}  сумма по смещениям сошлась={h['sum_ok']}  "
              f"data_start={h['data_start']:,}  "
              f"конец последнего тензора={h['last_tensor_end']:,}  разрыв={tail:+,}  "
              f"align={h['align']}  тензоров={h['tensors']}  nextn-тензоров={h['nextn']}  "
              f"blocks={h['blocks']}  nextn_layers={h['nextn_layers']}  ssm_alpha/beta={h['n_ssm']}  "
              f"file_type={h['file_type']}  шаблон={h['tmpl_len']}  imatrix={h['imatrix']}")
        if base is None:
            base = (p, h)
        else:
            diff = {k: (base[1][k], h[k]) for k in h if h[k] != base[1][k]}
            print(f"    отличия от {pathlib.Path(base[0]).parent.name}: {diff or 'нет'}")
            if h["tensors"] != base[1]["tensors"]:
                print("    ВНИМАНИЕ: разное число тензоров - это не копия одного прогона")

    print("\n=== 2. размер Q5_K_M в репозитории")
    try:
        size, names = api_size(Q5KM)
        print(f"{Q5KM}: {size:,} Б" if size else f"не найдена среди {len(names)} gguf")
        print("gguf в репозитории: " + ", ".join(n.removesuffix(".gguf").split("ABLITERATED.")[-1]
                                                 for n in sorted(names)))
    except (urllib.error.URLError, TimeoutError) as e:
        size = None
        print(f"[FAIL] API не ответил: {e!r} - размер Q5_K_M неизвестен")
        rc = 2

    print("\n=== 3. заголовок Q5_K_M (префикс 32 МиБ) -> вердикт меры")
    try:
        pref = fetch_prefix(Q5KM)
        if run_fit(str(pref)) != 0:
            print("[FAIL] мера на префиксе вернула ненулевой код")
            rc = 2
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        print(f"[FAIL] префикс не снят: {e!r}")
        rc = 2

    print("\n=== 4. место на дисках (этой минутой)")
    for d in ("C:\\", "D:\\", "E:\\", "G:\\"):
        try:
            u = shutil.disk_usage(d)
            print(f"{d} свободно {u.free / GIB:6.1f} ГиБ из {u.total / GIB:6.1f}")
        except OSError as e:
            print(f"{d} НЕ ДОСТУПНА: {e!r}")
    if size:
        print(f"Q5_K_M целиком = {size / GIB:.2f} ГиБ; перепаковка f32 даёт "
              f"+13 025 280 Б = {(size + 13_025_280) / GIB:.2f} ГиБ")
    print(f"\nrc={rc} (0 - всё снято, 2 - часть проверки не состоялась)")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
