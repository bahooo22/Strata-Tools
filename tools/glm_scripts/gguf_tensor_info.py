"""Читает таблицу тензоров GGUF без llama.cpp: имена, размеры, числовой dtype и байты на элемент.

Зачем: числовой dtype в GGUF — индекс перечисления ggml_type, которое по версиям сдвигается, поэтому мерка
считает байты/элемент из offset'ов и ne[] и по ним различает семейства квантов. Заодно показывает, у каких
тензоров одинаковый dtype и кратен ли n_in размеру блока (нужно, чтобы склеить две матрицы вдоль n_out).

    python -X utf8 gguf_tensor_info.py <путь к модели> [подстрока ...]
    python -X utf8 gguf_tensor_info.py <путь к модели> --hist
"""
import argparse
import os
import re
import struct
import sys

def name_of(dt, n, nbytes):
    """Имя типа по индексу из таблицы движка, с проверкой: предсказанные по блоку байты против фактических.

    Проверка и есть мерка: если индекс ошибочно трактован, байты не сойдутся, и строка покажет ✗ вместо
    уверенного имени.
    """
    if dt not in KNOWN:
        return "индекс %d (в таблице движка нет)" % dt
    nm, blk_b, blk_n = KNOWN[dt]
    if n % blk_n != 0:
        return "%s? (ne=%d не кратно блоку %d)" % (nm, n, blk_n)
    pred = n // blk_n * blk_b
    return "%s %s" % (nm, "✓" if pred == nbytes else "✗ по блоку ждали %d Б" % pred)

# Индексы ggml_type по первичнику: engine/third_party/llama.cpp/ggml/include/ggml.h:390-433
# (Q4_0=2, Q4_1=3, Q5_0=6, Q5_1=7, Q8_0=8, Q4_K=12, Q5_K=13, Q6_K=14, IQ4_NL=20, IQ4_XS=23).
# Таблица движка dequant_wide_parity.cpp:37 перечисляет только 12/13/14/23 — её мало, поэтому здесь полный набор
# измеряемых семейств. Байт на блок: 34 на 32 значения у Q8_0, 24 у Q5_1, 136 на 256 у IQ4_XS.
# Сверка по offset'ам обязана подтвердить предсказание: неверный индекс даёт ✗, а не уверенное имя.
KNOWN = {0: ("f32", 4, 1), 1: ("f16", 2, 1), 2: ("q4_0", 18, 32), 3: ("q4_1", 20, 32),
         6: ("q5_0", 22, 32), 7: ("q5_1", 24, 32), 8: ("q8_0", 34, 32),
         12: ("q4_k", 144, 256), 13: ("q5_k", 176, 256), 14: ("q6_k", 210, 256),
         20: ("iq4_nl", 66, 32), 23: ("iq4_xs", 136, 256)}


def rd_str(f):
    n = struct.unpack("<Q", f.read(8))[0]
    return f.read(n).decode("utf-8", "replace")


def skip_value(f, t):
    # типы метаданных GGUF: 0..6 целые/вещественные, 7 bool, 8 string, 9 array, 10..12 uint64/int64/float64
    if t in (0, 1, 2, 3, 4, 5, 6, 7, 10, 11, 12):
        sizes = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
        f.read(sizes[t])
    elif t == 8:                       # string
        rd_str(f)
    elif t == 9:                       # array
        et = struct.unpack("<I", f.read(4))[0]
        cnt = struct.unpack("<Q", f.read(8))[0]
        for _ in range(cnt):
            skip_value(f, et)
    else:
        raise SystemExit("неизвестный GGUF value type %d" % t)


def read(path):
    with open(path, "rb") as f:
        if f.read(4) != b"GGUF":
            raise SystemExit("не GGUF")
        ver = struct.unpack("<I", f.read(4))[0]
        nten = struct.unpack("<Q", f.read(8))[0]
        nkv = struct.unpack("<Q", f.read(8))[0]
        kv = {}
        for _ in range(nkv):
            k = rd_str(f)
            t = struct.unpack("<I", f.read(4))[0]
            if t == 8:
                kv[k] = rd_str(f)
            elif t == 9:
                et = struct.unpack("<I", f.read(4))[0]
                cnt = struct.unpack("<Q", f.read(8))[0]
                vals = []
                for _ in range(cnt):
                    if et == 8:
                        vals.append(rd_str(f))
                    else:
                        skip_value(f, et)
                        vals.append(None)
                kv[k] = vals
            else:
                skip_value(f, t)
                kv[k] = None
        ts = []
        for _ in range(nten):
            name = rd_str(f)
            nd = struct.unpack("<I", f.read(4))[0]
            ne = [struct.unpack("<Q", f.read(8))[0] for _ in range(nd)]
            dt = struct.unpack("<I", f.read(4))[0]
            off = struct.unpack("<Q", f.read(8))[0]
            ts.append(dict(name=name, ne=ne, dt=dt, off=off))
        align = int(kv.get("general.alignment") or 32)
        data_start = (f.tell() + align - 1) // align * align
    # байты тензора = разница offset'ов (последний - до конца файла)
    order = sorted(range(len(ts)), key=lambda i: ts[i]["off"])
    for j, i in enumerate(order):
        nxt = ts[order[j + 1]]["off"] if j + 1 < len(order) else os.path.getsize(path) - data_start
        ts[i]["bytes"] = nxt - ts[i]["off"]
    return ver, kv, ts, data_start


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("gguf")
    ap.add_argument("filter", nargs="*", help="подстроки имён тензоров")
    ap.add_argument("--hist", action="store_true", help="гистограмма dtype по всем тензорам")
    ap.add_argument("--layers", default="0,1,39", help="диапазон слоёв для блока: blk.{N}.<что>")
    ap.add_argument("--sabotage", action="store_true",
                    help="контроль мерки: считать индекс 13 типом с другим размером блока - сверка обязана показать ✗")
    args = ap.parse_args()
    if args.sabotage:
        KNOWN[13] = ("q6_k", 210, 256)   # заведомо неверный размер блока для attn_qkv: мерка обязана дать ✗
        print("саботаж: индекс 13 трактуем как q6_k (210 Б/256) вместо q5_k (176 Б/256)")
    ver, kv, ts, ds = read(args.gguf)
    arch = kv.get("general.architecture")
    print("%s: gguf v%d, тензоров %d, data offset %d, alignment %s" %
          (os.path.basename(args.gguf), ver, len(ts), ds, kv.get("general.alignment", 32)))
    print("архитектура: %s, имя: %s" % (arch, kv.get("general.name")))
    if arch:
        keys = sorted(k for k in kv if k.startswith(str(arch) + "."))
        for k in keys:
            if any(s in k for s in ("attention_count", "ssm", "hidden_size", "head", "expert", "ffn", "value_dim",
                                    "state_size", "conv", "attention.kv", "embd", "vocab")):
                print("   %-52s %s" % (k, kv[k]))
    if args.hist:
        h = {}
        for t in ts:
            n = 1
            for d in t["ne"]:
                n *= d
            if t["bytes"] * 8.0 / n > 1e6:   # 1-мерные (нормы, смещения) бит/вес не определяют
                continue
            e = h.setdefault(t["dt"], [0, 0, t["name"], t["bytes"] * 8.0 / n, 0])
            e[0] += 1
            e[1] += t["bytes"]
            if "✗" in name_of(t["dt"], n, t["bytes"]) or "нет" in name_of(t["dt"], n, t["bytes"]):
                e[4] += 1
        print("dtype: тензоров (кроме 1-мерных), байт, проверка блоков, пример имени")
        for dt, (c, tot, sample, bpw, bad) in sorted(h.items()):
            print("   %2d %-26s %5d  %12d Б  расхождений %d  пример %s"
                  % (dt, name_of(dt, 1, 1).split()[0], c, tot, bad, sample))
        return 0
    pats = args.filter or ["attn_qkv", "attn_gate", "ssm_out", "ssm_alpha", "ssm_beta", "ssm_conv", "wq", "wk", "wv",
                           "wo", "gate_up", "down", "shared"]
    lo, hi = (int(x) for x in args.layers.split(",")[:2]) if args.layers else (0, 0)
    shown = bad = 0
    for t in ts:
        if not any(p in t["name"] for p in pats):
            continue
        ml = re.search(r"blk\.(\d+)\.", t["name"])
        if ml and not (lo <= int(ml.group(1)) <= hi):
            continue
        n = 1
        for d in t["ne"]:
            n *= d
        nm = name_of(t["dt"], n, t["bytes"])
        if "✗" in nm or "нет" in nm:
            bad += 1
        print("   %-56s ne=%-22s dtype=%2d %-22s %10d Б  %5.3f Б/вес (%5.2f бит)  n_in%%256=%d"
              % (t["name"], "x".join(str(d) for d in t["ne"][:2]), t["dt"], nm, t["bytes"],
                 t["bytes"] * 1.0 / n, t["bytes"] * 8.0 / n, t["ne"][0] % 256))
        shown += 1
    if not shown:
        print("   ни одного тензора не показано; подстроки: %s, слои %s" % (",".join(pats), args.layers))
        return 1
    print("показано %d, сверка размера блока не прошла у %d" % (shown, bad))
    return 1 if bad else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
