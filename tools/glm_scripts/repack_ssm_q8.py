#!/usr/bin/env python3
"""Перепаковка ролей f32-пути движка (ssm_alpha/ssm_beta и всё прочее, что назовёт движок)
в f32 или Q8_0 - без переквантования остальных тензоров.

    python -X utf8 repack_ssm_q8.py <src.gguf> <dst.gguf> [--as f32|q8_0] [--roles <роль>] [--dry-run]
    python -X utf8 repack_ssm_q8.py --selftest
    python -X utf8 repack_ssm_q8.py --gguf-py <путь> ...

Поведение берётся из движка, а не из памяти скрипта: allow-list типов f32-пути и имена ролей
вычитываются из `q36_engine.cu` функциями `f32_allowed()` и `f32_roles()` меры
`huihui_vs_kat_fit_2026-11-15.py`. Роль переупаковывается, только если она в `f32_roles()`,
присутствует в файле и её тип вне allow-list. Прежняя версия скрипта реагировала исключительно на
`Q5_K` и для q4_k/q6_k молча писала файл с тем же отказом - это и есть тихий ложный успех, который
здесь заменяется явным списком и явным вердиктом.

Дефолтная цель - `f32`: ветка `t.type == 0` в `upload_f32` есть memcpy, то есть ровно ноль
добавленной ошибки. Цель `q8_0` оставлена ради побайтовой сопоставимости с уже измеренными файлами
стенда (`...-ssm-q8`); для неё движок требует `elements % 32 == 0`, при непригодном размере -
отказ с именем роли и подсказкой `--as f32`, молча подменять цель нельзя.

`general.file_type` не трогается: это метка размера, движок её не читает. Печатается в отчёте,
чтобы не выглядело забытым.
"""
from __future__ import annotations

import argparse
import collections
import importlib.util
import pathlib
import re
import struct
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
DEFAULT_GGUF_PY = pathlib.Path(r"C:\Projects\Strata-3060Ti\llama.cpp\gguf-py")
FIT_MEASURE = HERE / "huihui_vs_kat_fit_2026-11-15.py"
SELFTEST_DIR = pathlib.Path(r"E:\tmp\repack_selftest")

TYPE_NAMES = {
    0: "F32", 1: "F16", 2: "Q4_0", 3: "Q4_1", 6: "Q5_0", 7: "Q5_1", 8: "Q8_0", 9: "Q8_1",
    10: "Q2_K", 11: "Q3_K", 12: "Q4_K", 13: "Q5_K", 14: "Q6_K", 15: "Q8_K",
    16: "IQ2_XXS", 17: "IQ2_XS", 18: "IQ3_XXS", 19: "IQ1_S", 20: "IQ4_NL", 21: "IQ3_S",
    22: "IQ2_S", 23: "IQ4_XS", 24: "I8", 25: "I16", 26: "I32", 27: "I64", 28: "F64",
    29: "IQ1_M", 30: "BF16", 34: "TQ1_0", 35: "TQ2_0", 39: "MXFP4",
}
NAME_TO_ID = {v: k for k, v in TYPE_NAMES.items()}
TARGETS = {"f32": 0, "q8_0": 8}
# минимальная делимость числа элементов, которую требует движок для цели
TARGET_DIVISOR = {"f32": 1, "q8_0": 32}
# для справки: ветка iq4_xs в движке требует % 256, цели такой в скрипте нет
_FMT = {"u8": "B", "i8": "b", "u16": "H", "i16": "h", "u32": "I", "i32": "i", "f32": "f",
        "bool": "?", "u64": "Q", "i64": "q", "f64": "d"}


def align_up(x: int, a: int) -> int:
    return (x + a - 1) // a * a


def role_key(name: str) -> str:
    return re.sub(r"^blk\.\d+\.", "", name)


class Cur:
    def __init__(self, fh):
        self.fh = fh

    def take(self, n: int) -> bytes:
        b = self.fh.read(n)
        if len(b) != n:
            raise ValueError("файл кончился")
        return b

    def u(self, fmt: str):
        return struct.unpack("<" + fmt, self.take(struct.calcsize("<" + fmt)))[0]

    def string(self) -> str:
        n = self.u("Q")
        return self.take(n).decode("utf-8", "replace")


def read_value(cur: Cur):
    t = cur.u("I")
    meta = {0: "u8", 1: "i8", 2: "u16", 3: "i16", 4: "u32", 5: "i32", 6: "f32", 7: "bool",
            8: "string", 9: "array", 10: "u64", 11: "i64", 12: "f64"}[t]
    if meta == "string":
        return cur.string()
    if meta == "array":
        et = cur.u("I")
        n = cur.u("Q")
        if et == 8:
            return [cur.string() for _ in range(n)]
        fmt = _FMT[{0: "u8", 1: "i8", 2: "u16", 3: "i16", 4: "u32", 5: "i32", 6: "f32",
                    7: "bool", 10: "u64", 11: "i64", 12: "f64"}[et]]
        return list(struct.unpack(f"<{n}{fmt}", cur.take(struct.calcsize(fmt) * n)))
    fmt = _FMT[meta]
    return struct.unpack("<" + fmt, cur.take(struct.calcsize(fmt)))[0]


def import_gguf(gguf_py: pathlib.Path):
    if not gguf_py.is_dir():
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: каталог gguf-py не найден: {gguf_py}")
        raise SystemExit(2)
    sys.path.insert(0, str(gguf_py))
    try:
        import gguf
        from gguf.constants import GGML_QUANT_SIZES
    except Exception as exc:
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: gguf-py не импортируется из {gguf_py}: {exc}")
        raise SystemExit(2)
    return gguf, GGML_QUANT_SIZES


def import_fit():
    if not FIT_MEASURE.is_file():
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: мера не найдена: {FIT_MEASURE}")
        raise SystemExit(2)
    spec = importlib.util.spec_from_file_location("fit_measure", str(FIT_MEASURE))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read_header(path: pathlib.Path, GGML_QUANT_SIZES, gguf) -> dict:
    """v3-заголовок + метаданные + описатели тензоров; данные не читаются."""
    with path.open("rb") as fh:
        cur = Cur(fh)
        magic = cur.u("I")
        if magic != 0x46554747:
            raise SystemExit(f"не GGUF: {path}")
        version = cur.u("I")
        if version != 3:
            raise SystemExit(f"GGUF v{version}: поддерживается v3 - {path}")
        n_tensors = cur.u("Q")
        n_kv = cur.u("Q")
        meta_start = fh.tell()
        alignment = 32
        file_type = None
        arch = None
        for _ in range(n_kv):
            key = cur.string()
            val = read_value(cur)
            if key == "general.alignment" and isinstance(val, int) and val > 0:
                alignment = val
            elif key == "general.file_type":
                file_type = val
            elif key == "general.architecture":
                arch = val
        meta_end = fh.tell()
        fh.seek(meta_start)
        meta_bytes = fh.read(meta_end - meta_start)

        tensors = []
        for _ in range(n_tensors):
            name = cur.string()
            n_dims = cur.u("I")
            dims = [cur.u("Q") for _ in range(n_dims)]
            type_id = cur.u("I")
            offset = cur.u("Q")
            tensors.append({"name": name, "dims": dims, "type": type_id, "offset": offset,
                            "elements": int(np.prod(dims)) if dims else 0})
        infos_end = fh.tell()
    return {"path": path, "size": path.stat().st_size, "version": version,
            "n_tensors": n_tensors, "n_kv": n_kv, "meta": meta_bytes, "alignment": alignment,
            "file_type": file_type, "arch": arch, "tensors": tensors,
            "infos_end": infos_end, "data_start": align_up(infos_end, alignment),
            "sizes": GGML_QUANT_SIZES, "gguf": gguf}


def type_size(hh: dict, type_id: int, elements: int) -> int:
    bs, ts = hh["sizes"][hh["gguf"].GGMLQuantizationType(type_id)]
    return (elements // bs) * ts


def encode_infos(tensors) -> bytes:
    buf = bytearray()
    for t in tensors:
        nb = t["name"].encode("utf-8")
        buf += struct.pack("<Q", len(nb)) + nb
        buf += struct.pack("<I", len(t["dims"]))
        for d in t["dims"]:
            buf += struct.pack("<Q", d)
        buf += struct.pack("<I", t["new_type"])
        buf += struct.pack("<Q", t["new_offset"])
    return bytes(buf)


def header_bytes(hh: dict) -> bytes:
    return (struct.pack("<II", 0x46554747, hh["version"])
            + struct.pack("<QQ", hh["n_tensors"], hh["n_kv"]) + hh["meta"])


def plan(hh: dict, roles: set[str], allow: set[int], target: str) -> tuple[list, list]:
    """(план переупаковки, отказы). Ничего не пишет и не читает из данных."""
    gguf = hh["gguf"]
    conv, refuse = [], []
    for t in hh["tensors"]:
        key = role_key(t["name"])
        if key not in roles or t["type"] in allow:
            continue
        new_type = TARGETS[target]
        div = TARGET_DIVISOR[target]
        if t["elements"] % div:
            refuse.append(f"{t['name']}: элементов {t['elements']}, цель {target} требует "
                          f"кратность {div} - взять роль f32-путём (--as f32) или исключить "
                          f"--roles {key}")
            continue
        if new_type == TARGETS["q8_0"] and not hasattr(gguf, "quantize"):
            refuse.append(f"{t['name']}: цель q8_0 недоступна в gguf-py {hh['gguf_path']} "
                          f"(нет quantize)")
            continue
        old_size = type_size(hh, t["type"], t["elements"])
        new_size = type_size(hh, new_type, t["elements"])
        conv.append({"name": t["name"], "role": key, "old_type": t["type"], "new_type": new_type,
                     "elements": t["elements"], "old_size": old_size, "new_size": new_size})
    return conv, refuse


def layout(hh: dict, conv, target: str) -> tuple[list, int]:
    """Новые смещения: порядок тот же, каждый тензор выровнен по general.alignment."""
    by_name = {c["name"]: c for c in conv}
    out, pos = [], 0
    for t in hh["tensors"]:
        c = by_name.get(t["name"])
        new_type = c["new_type"] if c else t["type"]
        size = type_size(hh, new_type, t["elements"])
        off = align_up(pos, hh["alignment"])
        out.append(dict(t, new_type=new_type, new_offset=off,
                        old_size=type_size(hh, t["type"], t["elements"]), new_size=size))
        pos = off + size
    return out, pos


def convert_bytes(gguf, raw: bytes, old_type: int, new_type: int, elements: int) -> bytes:
    qold = gguf.GGMLQuantizationType(old_type)
    arr = gguf.dequantize(np.frombuffer(raw, dtype=np.uint8), qold)
    if new_type == TARGETS["f32"]:
        packed = np.asarray(arr, dtype=np.float32)
    else:
        try:
            packed = gguf.quantize(np.asarray(arr, dtype=np.float32),
                                   gguf.GGMLQuantizationType(new_type))
        except NotImplementedError as exc:
            raise SystemExit(f"цель недоступна в gguf-py: {exc}")
    return packed.tobytes()


def repack(hh: dict, dst: pathlib.Path, out_tensors, data_bytes: int) -> None:
    src = hh["path"]
    infos = encode_infos(out_tensors)
    head = header_bytes(hh)
    data_start = align_up(len(head) + len(infos), hh["alignment"])
    if data_start != hh["data_start"]:
        print(f"[note] data_start сместился: было {hh['data_start']}, стало {data_start}")
    with src.open("rb") as fh, dst.open("wb") as out:
        out.write(head)
        out.write(infos)
        pad = data_start - out.tell()
        if pad > 0:
            out.write(b"\0" * pad)
        for t in out_tensors:
            gap = data_start + t["new_offset"] - out.tell()
            if gap > 0:
                out.write(b"\0" * gap)
            fh.seek(hh["data_start"] + t["offset"])
            raw = fh.read(t["old_size"])
            if t["new_type"] != t["type"]:
                blob = convert_bytes(hh["gguf"], raw, t["type"], t["new_type"], t["elements"])
                if len(blob) != t["new_size"]:
                    raise SystemExit(f"{t['name']}: записалось {len(blob)} != {t['new_size']}")
                out.write(blob)
            else:
                out.write(raw)
        end = data_start + data_bytes
        if out.tell() < end:
            out.write(b"\0" * (end - out.tell()))


def verify(hh: dict, dst: pathlib.Path, roles: set[str], allow: set[int], fit,
           predicted_delta: int) -> tuple[int, list]:
    """Post-factum: результат перечитывается заголовком скрипта и меркой G.parse."""
    again = read_header(dst, hh["sizes"], hh["gguf"])
    bad = []
    counts = collections.Counter()
    for t in again["tensors"]:
        key = role_key(t["name"])
        if key in roles:
            counts[(key, t["type"])] += 1
            if t["type"] not in allow:
                bad.append(f"{t['name']}: после перепаковки тип "
                           f"{TYPE_NAMES.get(t['type'], t['type'])}({t['type']}) вне allow-list")
    delta = dst.stat().st_size - hh["size"]
    print(f"    перечитано заголовком: тензоров {again['n_tensors']}, "
          f"выровнено по {again['alignment']}, дельта файла {delta:+,} Б "
          f"(прогноз {predicted_delta:+,} Б)")
    if delta != predicted_delta:
        bad.append(f"дельта файла {delta:+,} Б не совпала с прогнозом {predicted_delta:+,} Б")
    try:
        ver, nt, nk, md, ts, dstart, fsz, al = fit.G.parse(str(dst))
        seen = collections.Counter(t["dtype"] for t in ts if role_key(t["name"]) in roles)
        print(f"    G.parse: v{ver} тензоров {nt} kv {nk} data_start {dstart} align {al}; "
              f"типы целевых ролей " + " ".join(f"{TYPE_NAMES.get(k, k)}({k})x{n}"
                                                for k, n in sorted(seen.items())))
    except Exception as exc:
        print(f"    G.parse: НЕ РАЗОШЛОСЬ ({exc}) - проверка не состоялась")
        bad.append("G.parse не разобрал результат")
    if bad:
        for b in bad:
            print(f"    [FAIL] {b}")
        return 1, bad
    return 0, []


def run(src: pathlib.Path, dst: pathlib.Path | None, target: str, roles_spec, dry_run,
        gguf_py: pathlib.Path) -> int:
    gguf, sizes = import_gguf(gguf_py)
    fit = import_fit()
    allow, _, f32_msg = fit.f32_allowed()
    engine_roles = fit.f32_roles()
    if not allow or not engine_roles:
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: allow-list={sorted(allow)}, роли={len(engine_roles)} "
              f"- гейты не вычитаны из {fit.Q36}")
        return 2
    if roles_spec:
        roles, unknown = set(), []
        for spec in roles_spec:
            hits = {r for r in engine_roles if r == spec or r.startswith(spec)}
            if hits:
                roles |= hits
            else:
                unknown.append(spec)
        if unknown:
            print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: ролей нет в f32_roles() движка: "
                  f"{', '.join(unknown)} (движок ждёт {sorted(engine_roles)})")
            return 2
    else:
        roles = set(engine_roles)

    hh = read_header(src, sizes, gguf)
    hh["gguf_path"] = gguf_py
    conv, refuse = plan(hh, roles, allow, target)
    print(f"{src.name}: arch={hh['arch']} тензоров={hh['n_tensors']} kv={hh['n_kv']} "
          f"align={hh['alignment']} file_type={hh['file_type']} размер={hh['size']:,} Б")
    print(f"    allow-list f32-пути: {sorted(allow)} = "
          f"{' '.join(TYPE_NAMES.get(i, str(i)) for i in sorted(allow))} (в исходнике: {f32_msg})")
    print(f"    цели ролей: {sorted(roles)} | роль вне allow-list: "
          f"{len({c['role'] for c in conv})}, тензоров к перепаковке: {len(conv)}")
    if refuse:
        for r in refuse:
            print(f"    [ОТКАЗ] {r}")
        print("ОТКАЗ: молча подменять цель нельзя - rc=1")
        return 1
    if not conv:
        print("    менять нечего: все роли f32-пути уже в допустимых типах")
        return 0
    by_role = collections.defaultdict(collections.Counter)
    for c in conv:
        by_role[c["role"]][f"{TYPE_NAMES.get(c['old_type'], c['old_type'])}"
                           f"({c['old_type']})->{TYPE_NAMES.get(c['new_type'])}"
                           f"({c['new_type']})"] += 1
    for role, cnt in sorted(by_role.items()):
        for k, n in sorted(cnt.items()):
            print(f"    {role:24s} {k} x{n}")
    out_tensors, data_bytes = layout(hh, conv, target)
    exp_start = align_up(len(header_bytes(hh)) + len(encode_infos(out_tensors)), hh["alignment"])
    predicted = exp_start + data_bytes - hh["size"]
    print(f"    прогноз: данных {data_bytes:,} Б, data_start {exp_start:,} Б, "
          f"дельта файла {predicted:+,} Б")
    if dry_run:
        print("    --dry-run: файл не пишется")
        return 0
    if dst is None:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: для записи нужен второй позиционный аргумент")
        return 2
    repack(hh, dst, out_tensors, data_bytes)
    print(f"    записано: {dst} ({dst.stat().st_size:,} Б)")
    rc, _ = verify(hh, dst, roles, allow, fit, predicted)
    if rc:
        return rc
    print(f"    [note] general.file_type не тронут: {hh['file_type']} - метка размера, "
          f"движок её не читает")
    print(f"готово: переупаковано {len(conv)} тензоров, цель {target}")
    return 0


def kv_str(buf: bytearray, key: str, val: str) -> None:
    nb = key.encode("utf-8")
    buf += struct.pack("<Q", len(nb)) + nb
    vb = val.encode("utf-8")
    buf += struct.pack("<IQ", 8, len(vb)) + vb


def kv_u32(buf: bytearray, key: str, val: int) -> None:
    nb = key.encode("utf-8")
    buf += struct.pack("<Q", len(nb)) + nb
    buf += struct.pack("<II", 4, val)


def build_synth(path: pathlib.Path, specs, alignment: int, gguf, sizes) -> None:
    """Мини-GGUF v3: specs = [(имя, dims, type_id)]. Данные - детерминированный шум."""
    meta = bytearray()
    kv_str(meta, "general.architecture", "qwen35moe")
    kv_str(meta, "tokenizer.ggml.pre", "qwen2-bpe")
    kv_u32(meta, "general.file_type", 15)
    kv_u32(meta, "general.alignment", alignment)
    kv_u32(meta, "qwen35moe.block_count", 1)
    tsz = []
    for name, dims, tid in specs:
        els = int(np.prod(dims))
        tsz.append((name, dims, tid, els, (els // sizes[gguf.GGMLQuantizationType(tid)][0])
                   * sizes[gguf.GGMLQuantizationType(tid)][1]))
    infos = bytearray()
    offs, pos = [], 0
    for name, dims, tid, els, nbytes in tsz:
        off = align_up(pos, alignment)
        offs.append(off)
        pos = off + nbytes
    for (name, dims, tid, els, nbytes), off in zip(tsz, offs):
        nb = name.encode("utf-8")
        infos += struct.pack("<Q", len(nb)) + nb
        infos += struct.pack("<I", len(dims))
        for d in dims:
            infos += struct.pack("<Q", d)
        infos += struct.pack("<IQ", tid, off)
    head = struct.pack("<II", 0x46554747, 3) + struct.pack("<QQ", len(tsz), 5) + bytes(meta)
    data_start = align_up(len(head) + len(infos), alignment)
    rng = np.random.default_rng(7)
    blob = bytearray()
    for (name, dims, tid, els, nbytes), off in zip(tsz, offs):
        pad = data_start + off - (len(head) + len(infos) + len(blob))
        if pad > 0:
            blob += b"\0" * pad
        blob += rng.integers(0, 256, size=nbytes, dtype=np.uint8).tobytes()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(head) + bytes(infos) + bytes(blob))


def selftest(gguf_py: pathlib.Path) -> int:
    gguf, sizes = import_gguf(gguf_py)
    fit = import_fit()
    allow, _, _ = fit.f32_allowed()
    roles = fit.f32_roles()
    if not allow or not roles:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: гейты не вычитаны из исходника")
        return 2
    SELFTEST_DIR.mkdir(parents=True, exist_ok=True)
    checks = []

    def dts(path: pathlib.Path) -> dict:
        again = read_header(path, sizes, gguf)
        return {role_key(t["name"]): t["type"] for t in again["tensors"]}

    # 1. q5_K -> q8_0: цель побайтово сопоставима с уже измеренными -ssm-q8 файлами стенда
    a = SELFTEST_DIR / "case1_q5k.gguf"
    build_synth(a, [("blk.0.ssm_alpha.weight", [256, 4], NAME_TO_ID["Q5_K"]),
                   ("blk.0.ssm_beta.weight", [256, 4], NAME_TO_ID["Q5_K"]),
                   ("blk.0.ssm_conv1d.weight", [4, 256], NAME_TO_ID["F32"]),
                   ("blk.0.ffn_down_exps.weight", [256, 4], NAME_TO_ID["Q4_K"])],
                32, gguf, sizes)
    b = SELFTEST_DIR / "case1_out.gguf"
    rc = run(a, b, "q8_0", [], False, gguf_py)
    got = dts(b) if b.exists() else {}
    checks.append(("q5_K -> q8_0: роль f32-пути переписана, MoE-роль не тронута",
                   rc == 0 and got.get("ssm_alpha.weight") == NAME_TO_ID["Q8_0"]
                   and got.get("ssm_beta.weight") == NAME_TO_ID["Q8_0"]
                   and got.get("ffn_down_exps.weight") == NAME_TO_ID["Q4_K"]))

    # 2. q4_K -> f32: байты результата равны dequantize исходника (ноль добавленной ошибки)
    a = SELFTEST_DIR / "case2_q4k.gguf"
    build_synth(a, [("blk.0.ssm_alpha.weight", [256, 4], NAME_TO_ID["Q4_K"]),
                    ("blk.0.ssm_norm.weight", [128], NAME_TO_ID["F32"])],
                32, gguf, sizes)
    b = SELFTEST_DIR / "case2_out.gguf"
    rc = run(a, b, "f32", [], False, gguf_py)
    ok = rc == 0 and b.exists() and dts(b).get("ssm_alpha.weight") == 0
    if ok:
        src_h = read_header(a, sizes, gguf)
        t_src = next(t for t in src_h["tensors"] if t["name"] == "blk.0.ssm_alpha.weight")
        with a.open("rb") as fh:
            fh.seek(src_h["data_start"] + t_src["offset"])
            raw = fh.read(type_size(src_h, t_src["type"], t_src["elements"]))
        expect = np.asarray(gguf.dequantize(np.frombuffer(raw, dtype=np.uint8),
                                            gguf.GGMLQuantizationType(t_src["type"])),
                            dtype=np.float32).tobytes()
        dst_h = read_header(b, sizes, gguf)
        t_dst = next(t for t in dst_h["tensors"] if t["name"] == "blk.0.ssm_alpha.weight")
        with b.open("rb") as fh:
            fh.seek(dst_h["data_start"] + t_dst["offset"])
            ok = fh.read(len(expect)) == expect
    checks.append(("q4_K -> f32: байты результата равны dequantize исходника", ok))

    # 3. роль уже в допуске -> «менять нечего», выходной файл не создаётся
    a = SELFTEST_DIR / "case3_ok.gguf"
    build_synth(a, [("blk.0.ssm_alpha.weight", [256, 4], NAME_TO_ID["Q8_0"]),
                    ("blk.0.ssm_beta.weight", [256, 4], NAME_TO_ID["F32"]),
                    ("blk.0.ssm_conv1d.weight", [4, 256], NAME_TO_ID["F32"])],
                32, gguf, sizes)
    b = SELFTEST_DIR / "case3_out.gguf"
    if b.exists():
        b.unlink()
    rc = run(a, b, "f32", [], False, gguf_py)
    checks.append(("всё в допуске: rc=0 и выходной файл не создан", rc == 0 and not b.exists()))

    # 4. дополнительный контроль: непригодный под q8_0 размер -> явный отказ до записи
    a = SELFTEST_DIR / "case4_odd.gguf"
    build_synth(a, [("blk.0.ssm_alpha.weight", [300, 1], NAME_TO_ID["Q4_K"])],
                32, gguf, sizes)
    b = SELFTEST_DIR / "case4_out.gguf"
    if b.exists():
        b.unlink()
    rc = run(a, b, "q8_0", [], False, gguf_py)
    checks.append(("элементов 300 под q8_0: rc=1 с подсказкой --as f32, файл не создан",
                   rc == 1 and not b.exists()))

    # 5. анти-вакуум самой пост-фактум проверки: заведомо непригодный результат обязан быть
    #    отвергнут (эквивалент «копии с намеренно сломанной целью» из плана)
    bad = SELFTEST_DIR / "case5_bad.gguf"
    build_synth(bad, [("blk.0.ssm_alpha.weight", [256, 4], NAME_TO_ID["Q4_K"])],
                32, gguf, sizes)
    hh_bad = read_header(bad, sizes, gguf)
    rc5, problems = verify(hh_bad, bad, {"ssm_alpha.weight"}, allow, fit, 0)
    checks.append(("пост-фактум проверка краснеет на роли вне allow-list",
                   rc5 == 1 and len(problems) == 1))

    leak = 0
    for name, ok in checks:
        print(f"{'OK  ' if ok else 'FAIL'} саботаж-контроль: {name}")
        leak += 0 if ok else 1
    print(f"случаев={len(checks)} пройдено={len(checks) - leak}")
    return 0 if leak == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser(add_help=True, description=(__doc__ or "").splitlines()[0])
    ap.add_argument("src", nargs="?")
    ap.add_argument("dst", nargs="?")
    ap.add_argument("--as", dest="target", default="f32", choices=sorted(TARGETS))
    ap.add_argument("--roles", dest="roles", action="append", default=[],
                    help="ограничить ролью (или префиксом роли) из f32_roles() движка")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--gguf-py", default=str(DEFAULT_GGUF_PY))
    a = ap.parse_args()
    gguf_py = pathlib.Path(a.gguf_py)
    if a.selftest:
        return selftest(gguf_py)
    if not a.src:
        print(__doc__)
        return 2
    src = pathlib.Path(a.src)
    if not src.is_file():
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: исходного файла нет: {src}")
        return 2
    dst = pathlib.Path(a.dst) if a.dst else None
    return run(src, dst, a.target, a.roles, a.dry_run, gguf_py)


if __name__ == "__main__":
    raise SystemExit(main())
