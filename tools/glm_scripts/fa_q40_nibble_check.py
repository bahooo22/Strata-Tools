#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Независимая проверка арифметики q4_0-загрузчика из q36_fa.cuh.

Сверяет ПОБИТОВО две формулы для всех (позиция, dim) одного ряда KV-головы:

  канон движка    kv_store<KV_Q4> / kv_load<KV_Q4>   (q36_engine.cu:303-313, 349-353)
                  и единственная сегодняшняя читалка q4_0 KV k_kv_f16_kv (631-643)
  загрузчик FA    if constexpr (Q40) в q36_fa.cuh    (K: 185-207, V: 250-269)

Заодно меряет три вещи, которые словами не докажешь:
  1) порядок полубайт (чётный dim = младший ниббл) и сборка 4 байт в uint32 little-endian;
  2) pack2/__halves2half2 -> uint4: какой half попадает в какое слово и в какой его половине;
  3) границы: i0+3 обязан оставаться внутри 18-байтного блока при c8 & 31 in {0,8,16,24}.

Режимы:
  (без аргументов) -- прогон на случайных данных, фиксированный seed, плюс краевые наборы
  --selftest      -- саботаж: три заведомо неверные формулы ОБЯЗАНЫ быть пойманы меркой,
                   иначе мерка бесполезна (зелёный результат ничего не стоит).
"""
import argparse
import random
import struct
import sys

BLK = 18       # байт в блоке q4_0: 2 Б fp16-масштаб + 16 Б нибблов на 32 значения
HD = 256       # head_dim, для которого написан загрузчик
ROWB = (HD // 32) * BLK   # 144 байта на (голову, позицию)


def h(f):
    """float -> fp16 биты (round-to-nearest-even, как __float2half_rn) -> обратно float."""
    return struct.unpack("<e", struct.pack("<e", f))[0]


def f32(x):
    """Округление до float32: в ядре произведение считается в одинарной точности
    ((float)(q - 8) * __half2float(d)), без этого мерка ловила бы ложные расхождения."""
    return struct.unpack("<f", struct.pack("<f", x))[0]


def q4_store(vals):
    """Канон kv_store<KV_Q4>: d = peak / -8, q = clamp(lrint(v/d + 8), 0, 15),
    байт = (q_chet | q_nechet << 4). Возвращает 18 байт блока."""
    assert len(vals) == 32
    amax, peak = 0.0, 0.0
    for v in vals:                       # warp_peak: максимум по |v|, пик с знаком
        if abs(v) > amax:
            amax, peak = abs(v), v
    d = peak / -8.0 if amax > 0.0 else 0.0
    idd = 1.0 / d if d != 0.0 else 0.0
    qs = bytearray(BLK)
    qs[0:2] = struct.pack("<e", h(d))
    q = []
    for v in vals:
        # lrintf = round-half-to-even, как numpy.rint
        r = int(round_half_even(v * idd + 8.0))
        q.append(max(0, min(15, r)))
    for lane in range(0, 32, 2):
        qs[2 + lane // 2] = (q[lane] & 0xF) | ((q[lane + 1] & 0xF) << 4)
    return bytes(qs), d


def round_half_even(x):
    """Явный round-half-to-even (lrintf при раундинг-моде RN, дефолт на x86/ARM)."""
    import math
    f = math.floor(x)
    diff = x - f
    if diff > 0.5:
        return f + 1
    if diff < 0.5:
        return f
    return f if f % 2 == 0 else f + 1     # ровно .5 -> к чётному


def q4_load_canon(block, i):
    """Канон kv_load<KV_Q4>: b = base[2 + (i>>1)], q = (i&1) ? b>>4 : b & 0xF, v = (q-8)*d."""
    d = struct.unpack("<e", block[0:2])[0]
    b = block[2 + (i >> 1)]
    q = (b >> 4) if (i & 1) else (b & 0xF)
    return f32((q - 8) * d)


def q4_load_fa(block, c8):
    """Формула загрузчика FA для 8 dim, начиная с c8: один uint32 из 4 байт, j-ное слово half2.

    Возвращает 8 значений в том же порядке, в каком они лягут в память S.kv[r][c8 .. c8+7]."""
    assert c8 % 8 == 0
    d = struct.unpack("<e", block[0:2])[0]          # *(const __half*) blk
    i0 = 2 + ((c8 & 31) >> 1)
    assert i0 + 3 < BLK, "чтение за пределы 18-байтного блока: c8 = %d" % c8
    w = block[i0] | (block[i0 + 1] << 8) | (block[i0 + 2] << 16) | (block[i0 + 3] << 24)
    out = []
    for j in range(4):
        v0 = ((w >> (8 * j)) & 0xF) - 8
        v1 = ((w >> (8 * j + 4)) & 0xF) - 8
        lo, hi = h(f32(v0 * d)), h(f32(v1 * d))  # pack2(__float2half_rn(v0), __float2half_rn(v1))
        # __halves2half2(lo, hi): .x = lo, .y = hi; little-endian -> lo в младших 16 битах.
        word = struct.pack("<e", lo) + struct.pack("<e", hi)
        out += [struct.unpack("<e", word[0:2])[0], struct.unpack("<e", word[2:4])[0]]
    return out


def gen_case(rng):
    """Один 32-значный блок: смесь масштабов, нули, знакочередование, точные .5 при делении."""
    kind = rng.randrange(5)
    if kind == 0:
        return [rng.uniform(-4, 4) for _ in range(32)]
    if kind == 1:
        return [0.0] * 32                                   # вырожденный d = 0
    if kind == 2:
        s = rng.choice([1e-4, 1.0, 5e3])
        return [s * rng.choice([-1, 1]) for _ in range(32)]  # все по модулю = пик
    if kind == 3:
        s = rng.uniform(0.01, 10)
        return [s * (k / 8.0 - 2.0) for k in range(32)]      # ровно на границах сетки квантов
    return [rng.uniform(-1e-8, 1e-8) for _ in range(32)]     # субнормалы в d


def gen_row(rng):
    """Один ряд KV-головы: HD = 256 значений = 8 блоков q4_0 по 32, смешанные краевые наборы."""
    vals = []
    for _ in range(HD // 32):
        vals += gen_case(rng)
    return vals


def pack_row(vals):
    """Ряд как он лежит в кэше: 8 блоков по 18 байт подряд, только нибблы и d (без заголовков)."""
    out = b""
    for b in range(HD // 32):
        block, _ = q4_store(vals[b * 32:(b + 1) * 32])
        out += block
    return out


def run(nrows=600, seed=20261107):
    rng = random.Random(seed)
    bad = []
    checked = 0
    for _ in range(nrows):
        vals = gen_row(rng)
        row = pack_row(vals)
        assert len(row) == ROWB, "длина ряда %d, ожидалось %d" % (len(row), ROWB)
        for c8 in range(0, HD, 8):
            blk = row[(c8 >> 5) * BLK:]          # ровно как в загрузчике: база + (c8 >> 5) * 18
            fa = q4_load_fa(blk, c8)
            for k in range(8):
                dim = c8 + k
                canon = h(q4_load_canon(row[(dim >> 5) * BLK:], dim & 31))   # путь k_kv_f16_kv
                checked += 1
                if struct.pack("<e", fa[k]) != struct.pack("<e", canon):
                    bad.append((c8, k, dim, fa[k], canon))
    row_layout_ok = ROWB == (HD // 32) * BLK == 144
    return {"checked": checked, "mismatch": len(bad), "sample": bad[:5], "row_bytes": ROWB,
            "row_layout_ok": row_layout_ok, "nrows": nrows}


def sabotaged(variant):
    """Заведомо неверная формула: возвращает (fa, canon)-пару, которую обязана поймать мерка.

    Данные подобраны так, чтобы соседние полубайты ОДНОГО байта различались: иначе кейс
    «перепутанные полубайты» совпадает с каноном и мерка выглядела бы рабочей, оставаясь слепой.
    Пик = 1.0 (vals[0]) -> d = -0.125; q(0.0) = 8, q(0.5) = 4, значит байт = 0x48: lo = 8, hi = 4.
    """
    vals = [0.0] * 32
    vals[0] = 1.0            # пик => d = peak / -8 = -0.125
    vals[10] = 0.0           # чётный dim 10 -> младший ниббл = 8
    vals[11] = 0.5           # нечётный dim 11 -> старший ниббл = 4
    block, _ = q4_store(vals)
    c8, k = 8, 3                       # dim 11 -> i = 11 -> нечётный, байт 2 + 5, старший ниббл
    i = c8 + k
    canon = h(q4_load_canon(block, i))
    d = struct.unpack("<e", block[0:2])[0]
    b = block[2 + (i >> 1)]
    q = (b >> 4) if (i & 1) else (b & 0xF)
    if variant == "nibble_swap":       # перепутаны местами старший и младший полубайт
        qs = (b & 0xF) if (i & 1) else (b >> 4)
        return h(f32((qs - 8) * d)), canon
    if variant == "no_zero_point":     # забыто смещение -8
        return h(f32(q * d)), canon
    if variant == "abs_d":               # знак d взят по модулю (пик пишется со знаком)
        return h(f32((q - 8) * abs(d))), canon
    raise AssertionError("неизвестный саботаж: " + variant)


def selftest():
    fails = []
    for v in ("nibble_swap", "no_zero_point", "abs_d"):
        got, want = sabotaged(v)
        if struct.pack("<e", got) == struct.pack("<e", want):
            fails.append("%s: мерка НЕ различает (саботаж выглядит как правда)" % v)
    # 1) граница: формула обязана оставаться внутри 18-байтного блока при любом c8 из ряда
    row = pack_row([0.3 * ((i % 17) - 8) for i in range(HD)])
    for c8 in range(0, HD, 8):
        try:
            q4_load_fa(row[(c8 >> 5) * BLK:], c8)
        except AssertionError as e:
            fails.append("c8 = %d: %s" % (c8, e))
    # 2) масштаб берётся из СВОЕГО блока: подменяем его масштабом первого блока - обязано разойтись
    d_first = struct.unpack("<e", row[0:2])[0]
    dim = 40                                   # второй блок (dim 32..63), c8 = 40
    base = (dim >> 5) * BLK
    b = row[base + 2 + ((dim & 31) >> 1)]
    q = (b >> 4) if (dim & 1) else (b & 0xF)
    got = h(f32((q - 8) * d_first))
    want = h(q4_load_canon(row[base:], dim & 31))
    if struct.pack("<e", got) == struct.pack("<e", want):
        fails.append("d из первого блока неотличим от d своего блока (кейс некусачий, заменить данные)")
    if fails:
        print("САМОТЕСТ ПРОВАЛЕН:")
        for f in fails:
            print("  - " + f)
        return 1
    print("САМОТЕСТ: 4/4 саботажа пойманы (полубайт, смещение, знак d, чужой масштаб), "
          "все c8 ряда читаются в границах блока")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true", help="проверить саму мерку на саботаже")
    ap.add_argument("--rows", type=int, default=600)
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    r = run(nrows=args.rows)
    print("рядов (позиций KV-головы): %d, байт в ряду: %d (ожидание 144: %s)"
          % (r["nrows"], r["row_bytes"], "да" if r["row_layout_ok"] else "НЕТ"))
    print("значений сверено побитово: %d" % r["checked"])
    if r["mismatch"] == 0:
        print("РАСХОЖДЕНИЙ НЕТ: формула загрузчика FA совпадает с kv_load<KV_Q4> побитово")
        print("ВЕРДИКТ: арифметика совпадает")
        return 0
    print("РАСХОЖДЕНИЙ: %d, первые (c8, k, dim, fa, canon): %s" % (r["mismatch"], r["sample"]))
    print("ВЕРДИКТ: арифметика расходится")
    return 1


if __name__ == "__main__":
    sys.exit(main())
