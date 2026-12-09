"""Сравнение дампов состояния q36 (STRATA_Q36_DUMP_STATE).

    python compare_state_dump.py a.bin b.bin
    python compare_state_dump.py --selftest

Формат дампа (dump-state.patch): 12 int32 заголовка - magic 0x53544154, версия, n_layers, n_gdn,
attn_li, N, s_elems, c_elems, pos, kv_type, kv_rows, kv_step; затем по каждому GDN-слою
s_elems float (S) и c_elems float (conv); затем N float (hlast); затем kv_rows*kv_step байт kq и столько же vq
(при kv_type == 0 (KV_F32) - kv_rows*HKV*HD float на kc и на vc; HKV считается как HD/32*kv_step... нет,
для F32 в заголовке kv_step == HD*4, и блок = kv_rows * (HD/32) * ... - см. kv_block_bytes; в этом скрипте
F32-дампы разбираются как kv_step байт на строку при kv_rows*HKV строках, что совпадает с раскладкой).
Печатает по каждому блоку SHA-256 и, для float-блоков, max_abs; rc=0 только если всё совпало побайтово.
"""
import argparse
import hashlib
import os
import random
import struct
import sys
import tempfile

MAGIC = 0x53544154
HDR = 13


def read_dump(path):
    with open(path, "rb") as f:
        raw = f.read()
    if len(raw) < HDR * 4:
        raise ValueError("файл короче заголовка: %d байт" % len(raw))
    h = struct.unpack("<%di" % HDR, raw[:HDR * 4])
    if h[0] != MAGIC:
        raise ValueError("не тот magic: 0x%08x" % (h[0] & 0xFFFFFFFF))
    magic, ver, n_layers, n_gdn, attn_li, N, s_elems, c_elems, pos, kv_type, kv_rows, kv_step, hkv = h
    blocks = []
    off = HDR * 4
    for l in range(n_gdn):
        for name, elems in (("S", s_elems), ("conv", c_elems)):
            nb = elems * 4
            blocks.append(("layer%02d/%s" % (l, name), raw[off:off + nb], "f32"))
            off += nb
    nb = N * 4
    blocks.append(("hlast", raw[off:off + nb], "f32"))
    off += nb
    if attn_li >= 0:   # kv_rows * HKV rows of kv_step bytes, two heads' caches
        nb = kv_rows * hkv * kv_step
        kq_name, vq_name = ("kq", "vq") if kv_type != 0 else ("kc", "vc")
        kind = "u8" if kv_type != 0 else "f32"
        blocks.append(("attn%02d/%s" % (attn_li, kq_name), raw[off:off + nb], kind))
        off += nb
        blocks.append(("attn%02d/%s" % (attn_li, vq_name), raw[off:off + nb], kind))
        off += nb
    if off != len(raw):
        raise ValueError("хвост: разобрано %d из %d байт" % (off, len(raw)))
    return h, blocks


def cmp_blocks(a, b, verbose=True):
    if len(a) != len(b):
        print("РАЗНОЕ ЧИСЛО БЛОКОВ: %d против %d" % (len(a), len(b)))
        return 1
    bad = 0
    for (na, da, ka), (nb, db, kb) in zip(a, b):
        if na != nb or ka != kb:
            print("%-18s НЕ СРАВНИМО: %s/%s против %s/%s" % (na, na, ka, nb, kb))
            bad += 1
            continue
        ha = hashlib.sha256(da).hexdigest()
        hb = hashlib.sha256(db).hexdigest()
        same = da == db
        mx, cs = "-", "-"
        if ka == "f32" and len(da) % 4 == 0:
            fa = struct.unpack("<%df" % (len(da) // 4), da)
            fb = struct.unpack("<%df" % (len(db) // 4), db)
            if not same:
                mx = "%.3e" % max(abs(x - y) for x, y in zip(fa, fb))
            dt = sum(x * y for x, y in zip(fa, fb))
            nra = sum(x * x for x in fa) ** 0.5
            nrb = sum(y * y for y in fb) ** 0.5
            cs = "%.6f" % (dt / (nra * nrb) if nra and nrb else 1.0)
        if same:
            if verbose:
                print("%-18s OK   sha %s cos %s" % (na, ha[:16], cs))
        else:
            bad += 1
            nd = sum(1 for x, y in zip(da, db) if x != y)
            print("%-18s РАСХОЖДЕНИЕ sha %s / %s, байт %d из %d, max_abs %s, cos %s"
                  % (na, ha[:16], hb[:16], nd, len(da), mx, cs))
    return bad


def dump_bytes(hdr, blocks):
    out = struct.pack("<%di" % HDR, *hdr)
    for _, data, _ in blocks:
        out += data
    return out


def selftest():
    n_layers, n_gdn, attn_li, N, s_elems, c_elems, pos, kv_type, kv_rows, kv_step, hkv = 41, 30, 0, 8, 16, 6, 4, 12, 4, 9, 2
    hdr = [MAGIC, 1, n_layers, n_gdn, attn_li, N, s_elems, c_elems, pos, kv_type, kv_rows, kv_step, hkv]
    rng = random.Random(7)
    blocks = []
    for l in range(n_gdn):
        blocks.append(("layer%02d/S" % l, struct.pack("<%df" % s_elems, *[rng.uniform(-1, 1) for _ in range(s_elems)]), "f32"))
        blocks.append(("layer%02d/conv" % l, struct.pack("<%df" % c_elems, *[rng.uniform(-1, 1) for _ in range(c_elems)]), "f32"))
    blocks.append(("hlast", struct.pack("<%df" % N, *[rng.uniform(-1, 1) for _ in range(N)]), "f32"))
    kv = bytes(rng.randrange(256) for _ in range(kv_rows * hkv * kv_step))
    blocks.append(("attn%02d/kq" % attn_li, kv, "u8"))
    blocks.append(("attn%02d/vq" % attn_li, kv[::-1], "u8"))
    with tempfile.TemporaryDirectory() as td:
        pa = os.path.join(td, "a.bin")
        with open(pa, "wb") as f:
            f.write(dump_bytes(hdr, blocks))
        rb = [(n, d, k) for n, d, k in blocks]
        # 1) тот же файл: обязано быть 0 расхождений
        if cmp_blocks(read_dump(pa)[1], rb, verbose=False) != 0:
            print("ОТКАЗ: одинаковые дампы признаны разными")
            return 1
        # 2) одна ячейка hlast: обязано поймать ровно один блок
        hb = list(blocks)
        f = list(struct.unpack("<%df" % N, hb[-3][1]))
        f[3] += 1e-3
        hb[-3] = ("hlast", struct.pack("<%df" % N, *f), "f32")
        bad = cmp_blocks(read_dump(pa)[1], hb, verbose=False)
        if bad != 1:
            print("ОТКАЗ: подмена hlast дала %d расхождений вместо 1" % bad)
            return 1
        # 3) битый заголовок: обязано упасть, а не молча пройти
        pb = os.path.join(td, "bad.bin")
        with open(pb, "wb") as f:
            f.write(b"\x00" * (HDR * 4))
        try:
            read_dump(pb)
        except ValueError:
            pass
        else:
            print("ОТКАЗ: битый заголовок прочитан без ошибки")
            return 1
    print("selftest ок: одинаковое = 0 расхождений, подмена hlast = 1, битый заголовок отбит")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("a", nargs="?")
    ap.add_argument("b", nargs="?")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.a or not a.b:
        ap.error("нужны два файла или --selftest")
    try:
        ha, ba = read_dump(a.a)
        hb, bb = read_dump(a.b)
    except ValueError as e:
        print("не читается: %s" % e)
        return 2
    print("A: pos %d, kv_type %d, layers %d/%d, s_elems %d, c_elems %d" % (ha[8], ha[9], ha[3], ha[2], ha[6], ha[7]))
    print("B: pos %d, kv_type %d, layers %d/%d, s_elems %d, c_elems %d" % (hb[8], hb[9], hb[3], hb[2], hb[6], hb[7]))
    if ha[8] != hb[8]:
        print("ВНИМАНИЕ: разная длина промпта (pos %d против %d) - сравнивать нельзя" % (ha[8], hb[8]))
        return 2
    bad = cmp_blocks(ba, bb, verbose=not a.quiet)
    print("ИТОГ: %s" % ("состояние совпало побитово" if bad == 0 else "расхождений %d" % bad))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
