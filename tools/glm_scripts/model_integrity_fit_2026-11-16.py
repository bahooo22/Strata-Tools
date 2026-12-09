#!/usr/bin/env python3
"""Мерка целостности GGUF (план 16.11, шаг 1).

Задачи:
  1. заголовок GGUF v3 читается, n_tensors/n_kv сходится;
  2. ГЕЙТ ПРОТИВ ОБРЕЗА: data_start + max(offset+размер) == фактический размер файла
     (прежняя мерка «сумма по смещениям» считала от фактического размера и молча
     съедала файл, обрезанный на 35 520 Б);
  3. метаданные: arch, block_count, vocab, SHA1 chat_template, nextn (kv и тензоры
     predictor) — ответ «есть ли MTP» по фактическим тензорам, не по имени;
  4. для *-ssm-f32: все ssm_alpha/ssm_beta в F32;
  5. сверка ожидаемого размера по --expect (подстрока=байты);
  6. группировка по --basis: файлы одной группы обязаны совпасть по chat_template
     SHA1 + vocab + arch + block_count (вопрос «один базис в двух квантах ли huihui»).

Парсинг GGUF НЕ дублируется: read_header/type_size берутся из repack_ssm_q8.py,
gguf-py — из дерева llama.cpp.

    python -X utf8 model_integrity_fit_2026-11-16.py --selftest
    python -X utf8 model_integrity_fit_2026-11-16.py [--expect ПОДСТРОКА=Байты]... \
        [--basis ГРУППА=файл]... файл1.gguf [файл2 ...]

rc: 0 — чисто; 1 — находка; 2 — проверка не состоялась (файл/библиотека/формат).
"""
from __future__ import annotations

import argparse
import hashlib
import io
import pathlib
import re
import struct
import sys
import tempfile

GLM_SCRIPTS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts")
REPACK = GLM_SCRIPTS / "repack_ssm_q8.py"

# известные эталоны размеров (HF-оригинал + дельта перепаковки 13 025 280 Б)
DEFAULT_EXPECT = [
    (r"KAT.*Q5_K_M-ssm-f32", 25_360_558_784),
    (r"huihui.*q5_k_m-ssm-f32", 24_742_157_152),
    (r"Huihui.*i1-IQ4_XS", 18_728_779_424),
    (r"KAT.*i1-IQ4_XS", 19_179_522_752),
]


def load_repack():
    if not REPACK.is_file():
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет {REPACK}")
        raise SystemExit(2)
    import importlib.util
    spec = importlib.util.spec_from_file_location("rp", str(REPACK))
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except (SystemExit, Exception) as exc:   # repack на битом пути зовёт SystemExit(2)
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: repack-модуль: {type(exc).__name__}: {exc}")
        print("подсказка: нужен python с numpy, напр. C:\\Projects\\Strata-3060Ti\\engine\\.venv\\Scripts\\python.exe")
        raise SystemExit(2)
    return mod


def walk_meta(rp, hh) -> dict:
    """Повторный проход по сохранённому блоку метаданных; только нужные ключи."""
    cur = rp.Cur(io.BytesIO(hh["meta"]))
    out = {"kv": {}, "chat_sha1": "", "vocab": None}
    n_kv = hh["n_kv"]
    for _ in range(n_kv):
        key = cur.string()
        val = rp.read_value(cur)
        if key in ("general.architecture", "general.name",
                   "tokenizer.ggml.model", "tokenizer.ggml.eos_token_id",
                   "tokenizer.ggml.bos_token_id") or ".block_count" in key \
                or ".expert_used" in key or "nextn" in key.lower() \
                or key == "general.alignment":
            out["kv"][key] = val
        elif key == "tokenizer.chat_template" and isinstance(val, str):
            out["chat_sha1"] = hashlib.sha1(val.encode("utf-8")).hexdigest()[:12]
        elif key == "tokenizer.ggml.tokens" and isinstance(val, list):
            out["vocab"] = len(val)
    return out


def check_file(rp, gguf, sizes, path: pathlib.Path, expects, basis_of) -> tuple[int, list]:
    """Возвращает (уровень, строки отчёта): 0 ок, 1 находка, 2 не состоялось."""
    lines = [f"--- {path}"]
    level = 0
    if not path.is_file():
        return 1, lines + ["НАХОДКА: файл не существует"]
    try:
        hh = rp.read_header(path, sizes, gguf)
    except SystemExit as exc:
        return 2, lines + [f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: заголовок: {exc}"]
    except Exception as exc:
        return 2, lines + [f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: заголовок: {type(exc).__name__}: {exc}"]

    meta = walk_meta(rp, hh)
    arch = meta["kv"].get("general.architecture")
    blocks = meta["kv"].get(f"{arch}.block_count")
    nextn_kv = {k: v for k, v in meta["kv"].items() if "nextn" in k.lower()}
    pred_tensors = [t["name"] for t in hh["tensors"]
                    if t["name"].startswith("predictor.") or ".predictor." in t["name"]]

    # гейт 2: обрез/хвост
    end = 0
    for t in hh["tensors"]:
        try:
            sz = rp.type_size(hh, t["type"], t["elements"])
        except Exception as exc:
            return 2, lines + [f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: тип {t['type']} ({t['name']}): {exc}"]
        end = max(end, hh["data_start"] + t["offset"] + sz)
    diff = hh["size"] - end
    if diff < 0:
        level = max(level, 1)
        lines.append(f"НАХОДКА: обрез — нужно {end}, файл {hh['size']} (не хватает {-diff} Б)")
    elif diff >= hh["alignment"]:
        level = max(level, 1)
        lines.append(f"НАХОДКА: хвост {diff} Б сверх последнего тензора (>= alignment {hh['alignment']})")
    else:
        lines.append(f"гейт обреза: OK (зазор {diff} Б < alignment {hh['alignment']})")

    # гейт 4: ssm-роли в F32 для перепаковок
    ssm = [t for t in hh["tensors"] if "ssm_alpha" in t["name"] or "ssm_beta" in t["name"]]
    if ssm:
        bad = sorted({t["type"] for t in ssm} - {0})
        if "-ssm-f32" in path.name.lower():
            if bad:
                level = max(level, 1)
                lines.append(f"НАХОДКА: ssm-роли не в F32: type_id={bad}")
            else:
                lines.append(f"ssm-f32: OK ({len(ssm)} тензоров в F32)")
        else:
            tnames = {rp.TYPE_NAMES.get(tid, f"type{tid}")
                      for tid in {t["type"] for t in ssm}}
            lines.append(f"ssm-роли (инфо, {len(ssm)} шт): {sorted(tnames)}")

    # гейт 5: ожидаемый размер
    for pat, want in expects:
        if re.search(pat, path.name, re.IGNORECASE):
            if hh["size"] != want:
                level = max(level, 1)
                lines.append(f"НАХОДКА: размер {hh['size']} != ожидаемый {want} ({pat})")
            else:
                lines.append(f"размер: OK == {want} ({pat})")

    lines.append(
        f"v{hh['version']} n_tensors={hh['n_tensors']} n_kv={hh['n_kv']} arch={arch} "
        f"blocks={blocks} vocab={meta['vocab']} chat_sha1={meta['chat_sha1']} "
        f"nextn_kv={nextn_kv} predictor_тензоров={len(pred_tensors)} "
        f"basis_группа={basis_of.get(str(path), '-')}")
    return level, lines


def synth_gguf(rp, path: pathlib.Path, truncate_bytes: int | None):
    """Минимальный честный GGUF v3: 1 kv + 1 F32-тензор (128 эл-тов = 512 Б)."""
    kv = struct.pack("<Q", 20) + b"general.architecture" \
        + struct.pack("<I", 8) + struct.pack("<Q", 4) + b"test"
    assert len(b"general.architecture") == 20
    info = struct.pack("<Q", 7) + b"blk.0.w" + struct.pack("<I", 2) \
        + struct.pack("<Q", 8) + struct.pack("<Q", 16) + struct.pack("<I", 0) + struct.pack("<Q", 0)
    assert len(b"blk.0.w") == 7
    head = (b"GGUF" + struct.pack("<I", 3) + struct.pack("<Q", 1)
            + struct.pack("<Q", 1) + kv + info)
    data = bytes(512)
    pad = (-len(head)) % 32
    blob = head + bytes(pad) + data
    if truncate_bytes is not None:
        blob = blob[:truncate_bytes]
    path.write_bytes(blob)


def selftest(rp, gguf, sizes) -> int:
    fails = 0
    with tempfile.TemporaryDirectory(prefix="mif-selftest-") as td:
        tdp = pathlib.Path(td)
        good = tdp / "good.gguf"
        synth_gguf(rp, good, None)
        lvl, out = check_file(rp, gguf, sizes, good, [], {})
        print("[самотест good]", *out, sep="\n  ")
        if lvl != 0:
            fails += 1
            print("  САМОТЕСТ: good-файл не принят")
        cut = tdp / "cut.gguf"
        full = good.stat().st_size
        synth_gguf(rp, cut, full - 100)
        lvl, out = check_file(rp, gguf, sizes, cut, [], {})
        print("[самотест обрез]", *out, sep="\n  ")
        if lvl != 1 or not any("обрез" in l for l in out):
            fails += 1
            print("  САМОТЕСТ: обрез не пойман гейтом 2")
        bad = tdp / "bad.gguf"
        bad.write_bytes(b"not a gguf file at all")
        lvl, out = check_file(rp, gguf, sizes, bad, [], {})
        print("[самотест мусор]", *out, sep="\n  ")
        if lvl != 2:
            fails += 1
            print("  САМОТЕСТ: мусор не дал rc=2")
        miss = tdp / "absent.gguf"
        lvl, out = check_file(rp, gguf, sizes, miss, [], {})
        if lvl != 1 or not any("не существует" in l for l in out):
            fails += 1
            print("  САМОТЕСТ: отсутствующий файл не помечен находкой")
    print(f"САМОТЕСТ: {'OK' if fails == 0 else f'ПРОВАЛ ({fails})'}")
    return 0 if fails == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--expect", action="append", default=[],
                    help="ПОДСТРОКА=БАЙТЫ (повторяемо)")
    ap.add_argument("--basis", action="append", default=[],
                    help="ГРУППА=файл (повторяемо); внутри группы файлы обязаны совпасть")
    a = ap.parse_args()

    rp = load_repack()
    gguf, sizes = rp.import_gguf(rp.DEFAULT_GGUF_PY)

    if a.selftest and not a.files:
        return selftest(rp, gguf, sizes)

    expects = list(DEFAULT_EXPECT)
    for e in a.expect:
        pat, _, val = e.partition("=")
        try:
            expects.append((pat, int(val)))
        except ValueError:
            print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: битый --expect: {e}")
            return 2

    basis_of: dict[str, str] = {}
    groups: dict[str, list[str]] = {}
    for b in a.basis:
        grp, _, f = b.partition("=")
        if not f or not pathlib.Path(f).is_file():
            print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: битый --basis: {b}")
            return 2
        basis_of[f] = grp
        groups.setdefault(grp, []).append(f)

    worst = 0
    all_lines: list[str] = []
    sigs: dict[str, list] = {}
    for f in a.files:
        p = pathlib.Path(f)
        lvl, lines = check_file(rp, gguf, sizes, p, expects, basis_of)
        worst = max(worst, lvl)
        all_lines += lines
        if lvl <= 1 and p.is_file():
            try:
                hh = rp.read_header(p, sizes, gguf)
                meta = walk_meta(rp, hh)
                sigs.setdefault(basis_of.get(f, ""), []).append(
                    (f, meta["chat_sha1"], meta["vocab"],
                     meta["kv"].get("general.architecture"),
                     meta["kv"].get(f"{meta['kv'].get('general.architecture')}.block_count")))
            except Exception:
                pass
    print("\n".join(all_lines))

    for grp, lst in sigs.items():
        if not grp or len(lst) < 2:
            continue
        base = lst[0]
        for other in lst[1:]:
            if other[1:] != base[1:]:
                worst = max(worst, 1)
                print(f"НАХОДКА: базис '{grp}' расходится: {base[0]} vs {other[0]}")
            else:
                print(f"базис '{grp}': ОДИН И ТОТ ЖЕ (chat_sha1/vocab/arch/blocks совпали)")

    print(f"ИТОГ: {'ЧИСТО' if worst == 0 else ('НАХОДКИ' if worst == 1 else 'ПРОВЕРКА НЕ СОСТОЯЛАСЬ')}")
    return worst


if __name__ == "__main__":
    raise SystemExit(main())
