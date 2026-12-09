#!/usr/bin/env python3
"""Разбор заголовка GGUF и расчёт --n-cpu-moe по ФАКТИЧЕСКИМ размерам тензоров.

Данных не касаемся: читаем только magic/version/счётчики, KV-метаданные и список
тензоров (имена, формы, dtype, offset). Байт на тензор берём из РАЗНОСТИ offset'ов
(расположение data-секции в самом файле), а не из таблицы типов, которую можно
перепутать; таблица нужна только чтобы показать BPW. Сумма разностей обязана равняться
`file_size - data_start` - внутренний контроль меры.

Что считается:
  (а) байты на слой всего и отдельно MoE-expert (ffn_{gate,up,down}_exps - ровно то,
      что переносит в RAM --n-cpu-moe; shared MLP `*shexp` и router НЕ переносится);
  (б) ГиБ весов на GPU при ncmoe = 20..32: GPU = всё_в_файле - K * expert_на_слой;
  (в) KV на токен: число KV-слоёв берём из ФАКТИЧЕСКИХ имён (attn_k/attn_v есть только
      в full-attention слоях гибрида), размеры - из метаданных (head_count_kv,
      key_length, value_length); плюс GDN/SSM-состояние на последовательность из
      ssm.* - оно тоже живёт в CUDA0 KV buffer и его нельзя забыть.

Граница: веса_на_GPU <= VRAM - KV(окно) - GDN - «прочее» (compute buffer + контекст CUDA).
«Прочее» - параметр, а не догадка: 0.6 ГиБ по критерию заказчицы и 675.0 МиБ по замеру
llama-bench-ik-iq4xs-base.log (compute 489.00 + 186.2 контекст из разности 7987 и 7800.8
окуппанси в grid-2026-11-08.md).

--calib подаёт фактическую лестницу из штатных батников и делает две вещи: проверяет, что
расчёт НИКОГДА не требует ncmoe больше рабочего (саботаж-контроль задачи), и обратным ходом
показывает, какое «прочее» было бы нужно, чтобы рабочий K оказался ровно границей. Ladder
привязана к файлу модели: KAT IQ4_XS (katcoder, 17.862 ГиБ) и HauhauCS IQ4_XS (17.443 ГиБ) -
РАЗНЫЕ gguf, лестницу 26/28/30 из run_llama_32k/fast_*.bat переносить на HauhauCS нельзя.

Запуск (только CPU):
  python -X utf8 gguf_expert_sizes.py --census <gguf>
  python -X utf8 gguf_expert_sizes.py --meta   <gguf>
  python -X utf8 gguf_expert_sizes.py --calc   <gguf> [--kv q4_0] [--others 614.4,675]
  python -X utf8 gguf_expert_sizes.py --calc   <gguf> --calib 65536=28,98304=30
  python -X utf8 gguf_expert_sizes.py --selftest
"""
import argparse
import json
import pathlib
import struct
import sys

MIB = 1024 ** 2
GIB = 1024 ** 3

MT = {0: "u8", 1: "i8", 2: "u16", 3: "i16", 4: "u32", 5: "i32", 6: "f32", 7: "bool",
      8: "str", 9: "arr", 10: "u64", 11: "i64", 12: "f64"}
# ggml type -> (элементов в блоке, байт в блоке): ТОЛЬКО для BPW в отчёте.
GT = {0: (1, 4), 1: (1, 2), 2: (1, 2), 3: (32, 18), 4: (32, 20), 5: (32, 24), 6: (32, 28),
      7: (32, 33), 8: (32, 40), 9: (256, 84), 10: (256, 110), 11: (256, 144),
      12: (256, 176), 13: (256, 210), 15: (256, 66), 16: (256, 71), 17: (256, 110),
      19: (32, 18), 20: (256, 128), 21: (256, 94), 22: (256, 136), 23: (1, 1),
      24: (1, 2), 25: (1, 4), 26: (1, 8), 28: (1, 2)}
KV_TYPE_BLOCK = {"f32": (1, 4), "f16": (1, 2), "bf16": (1, 2), "q4_0": (32, 18),
                 "q4_1": (32, 20), "q5_0": (32, 24), "q5_1": (32, 28), "q8_0": (32, 33)}


class R:
    """Линейный читатель заголовка: буфер + курсор, уплотнение раз в COMPACT байт.

    Прежний `self.buf = self.buf[n:]` копировал ОСТАТОК буфера на каждой записи;
    на массиве из 248 320 строк и f32-scores это O(записей x размер чанка) -
    единицы минут на один gguf вместо миллисекунд.
    """

    COMPACT = 1 << 20

    def __init__(self, fh):
        self.f = fh
        self.buf = b""
        self.off = 0
        self.pos = 0

    def _compact(self):
        if self.off >= R.COMPACT:
            self.buf = self.buf[self.off:]
            self.off = 0

    def need(self, n):
        while len(self.buf) - self.off < n:
            self._compact()
            chunk = self.f.read(max(1 << 20, n - (len(self.buf) - self.off)))
            if not chunk:
                raise EOFError("файл кончился раньше заголовка")
            self.buf += chunk

    def take(self, n):
        self.need(n)
        out = self.buf[self.off:self.off + n]
        self.off += n
        self.pos += n
        return out

    def u(self, fmt):
        return struct.unpack("<" + fmt, self.take(struct.calcsize("<" + fmt)))[0]

    def s(self):
        return self.take(self.u("Q")).decode("utf-8", "replace")


def parse(path):
    md, ts = {}, []
    with open(path, "rb") as fh:
        r = R(fh)
        if r.take(4) != b"GGUF":
            raise ValueError("это не GGUF")
        ver = r.u("I")
        nt, nk = (r.u("Q"), r.u("Q")) if ver >= 2 else (r.u("I"), r.u("I"))

        def val(t):
            name = MT[t]
            if name == "str":
                return r.s()
            if name == "arr":
                et, n = r.u("I"), r.u("Q")
                return [val(et) for _ in range(n)]
            if name == "bool":
                return r.u("B") != 0
            f = {"u8": "B", "i8": "b", "u16": "H", "i16": "h", "u32": "I", "i32": "i",
                 "f32": "f", "u64": "Q", "i64": "q", "f64": "d"}[name]
            return r.u(f)

        for _ in range(nk):
            k = r.s()
            md[k] = val(r.u("I"))
        align = int(md.get("general.alignment", 32))
        for _ in range(nt):
            nm = r.s()
            dims = [r.u("Q") for _ in range(r.u("I"))]
            ts.append({"name": nm, "dims": dims, "dtype": r.u("I"), "off": r.u("Q")})
        data_start = (r.pos + align - 1) // align * align
    fsz = pathlib.Path(path).stat().st_size
    return ver, nt, nk, md, ts, data_start, fsz, align


def sizes_from_offsets(ts, data_start, fsz, path):
    order = sorted(ts, key=lambda t: t["off"])
    tot_data = fsz - data_start
    for i, t in enumerate(order):
        t["bytes"] = (order[i + 1]["off"] - t["off"]) if i + 1 < len(order) else tot_data - t["off"]
    s = sum(t["bytes"] for t in ts)
    if s != tot_data:
        print(f"КОНТРОЛЬ НЕ СОШЛОСЬ: сумма разностей {s} != data-секция {tot_data} "
              f"({s - tot_data}) - {path}", file=sys.stderr)
        return False
    return True


def elems(dims):
    n = 1
    for d in dims:
        n *= d
    return n


def layer_of(name):
    p = name.split(".")
    if p[0] == "blk" and len(p) > 1 and p[1].isdigit():
        return int(p[1])
    return None


def suffix(name):
    p = name.split(".")
    return ".".join(p[2:]) if len(p) > 2 else name


def is_expert(t):
    """MoE-эксперты: ffn_*_exps.* - единственное, что сдвигает --n-cpu-moe.
    shared MLP (`ffn_*_shexp`), router (`ffn_gate_inp`) и attention не сдвигаются."""
    return t["name"].startswith("blk.") and "_exps." in t["name"]


def census(ts):
    out = {}
    for t in ts:
        k = ("expert" if is_expert(t) else "per-layer-other" if t["name"].startswith("blk.")
             else "non-layer")
        d = out.setdefault(k, {"n": 0, "bytes": 0, "suf": {}})
        d["n"] += 1
        d["bytes"] += t["bytes"]
        s = d["suf"].setdefault(suffix(t["name"]), {"n": 0, "bytes": 0})
        s["n"] += 1
        s["bytes"] += t["bytes"]
    return out


def per_layer(ts):
    per = {}
    for t in ts:
        L = layer_of(t["name"])
        if L is None:
            continue
        d = per.setdefault(L, {"exp": 0, "oth": 0, "kvt": 0})
        d["exp" if is_expert(t) else "oth"] += t["bytes"]
    return per


def kv_and_gdn(md, ts):
    """KV на токен и GDN-state на последовательность - из метаданных и фактических имён."""
    arch = md["general.architecture"]
    g = lambda k, d=None: md.get(f"{arch}.{k}", d)
    hc, hkv = g("attention.head_count"), g("attention.head_count_kv")
    kl, vl = g("attention.key_length"), g("attention.value_length")
    if kl is None:
        kl = g("attention.head_length")
    vl = vl if vl is not None else kl
    if isinstance(hkv, list):
        heads_by_layer = dict(enumerate(hkv))
    else:
        heads_by_layer = None
    kv_layers = sorted({layer_of(t["name"]) for t in ts
                        if suffix(t["name"]) in ("attn_k.weight", "attn_v.weight",
                                                 "attn_keys.weight", "attn_values.weight")})
    bpe = KV_TYPE_BLOCK["q4_0"][1] / KV_TYPE_BLOCK["q4_0"][0]
    per_tok = 0.0
    for L in kv_layers:
        h = (heads_by_layer or {}).get(L, hkv) or 0
        per_tok += h * (kl + vl) * bpe
    # GDN/SSM: линейные слои = те, у которых есть attn_qkv (гибрид) без attn_k/attn_v
    lin = sorted({layer_of(t["name"]) for t in ts if suffix(t["name"]) == "attn_qkv.weight"}
                 - set(kv_layers))
    nvh, ss, grp = g("ssm.time_step_rank"), g("ssm.state_size"), g("ssm.group_count")
    inner, conv = g("ssm.inner_size"), g("ssm.conv_kernel")
    gdn_per_layer = 0.0
    if lin and None not in (nvh, ss, grp, inner, conv):
        key_dim, val_dim = grp * ss, inner
        rec = nvh * ss * ss * 4.0                      # регрентное состояние, f32
        cv = (2 * key_dim + val_dim) * (conv - 1) * 4.0  # conv-состояние, f32
        gdn_per_layer = rec + cv
    return {"arch": arch, "head_count": hc, "head_kv": hkv, "key_len": kl, "val_len": vl,
            "kv_layers": len(kv_layers), "bytes_per_token": per_tok, "bpe": bpe,
            "linear_layers": len(lin), "gdn_mib_per_layer": gdn_per_layer / MIB,
            "gdn_mib_total": gdn_per_layer * len(lin) / MIB,
            "block_count": g("block_count")}


def gpu_weights_mib(total, per, k):
    """Стоки llama.cpp: -ngl 99 + --n-cpu-moe K = в RAM уходят expert-тензоры
    ПЕРВЫХ K слоёв; всё остальное (embed, output, attention, shared MLP, router) на GPU."""
    by = {L: v["exp"] for L, v in per.items()}
    moved = sum(by[i] for i in range(min(k, max(by) + 1)))
    return (total - moved) / MIB, moved / MIB


def parse_ladder(spec):
    """«65536=28,98304=30» -> [(65536, 28), (98304, 30)] - фактическая лестница из батников."""
    out = []
    for item in (spec or "").split(","):
        item = item.strip()
        if not item:
            continue
        w, k = item.split("=")
        out.append((int(w), int(k)))
    return out


def boundary(total, per, n_layer, kv, w, other, vram_mib):
    """Граница для одного окна: минимальный ncmoe, при котором веса влезают."""
    kvm = kv["bytes_per_token"] * w / MIB
    budget = vram_mib - kvm - kv["gdn_mib_total"] - other
    k = next((i for i in range(n_layer + 1) if gpu_weights_mib(total, per, i)[0] <= budget), None)
    resv = (budget - gpu_weights_mib(total, per, k)[0]) if k is not None else None
    return kvm, budget, k, resv


def check_ladder(total, per, n_layer, kv, ladder, others, vram_mib):
    """САБОТАЖ-КОНТРОЛЬ ЗАДАЧИ.

    Больше ncmoe = меньше весов на GPU, поэтому фактический рабочий K обязан быть НЕ МЕНЬШЕ
    расчётного минимума. Если метод требует K больше того, что реально работает и даёт числа,
    метод неверен. Проверяем на каждом замеренном окне и для каждого «прочее».
    """
    print("саботаж-контроль: фактическая лестница против расчётного минимума")
    print("    окно | факт K | расчёт K_min (прочее)      | вердикт")
    fails = 0
    for w, k_fact in ladder:
        cells, ok = [], True
        for other in others:
            _, _, k_min, _ = boundary(total, per, n_layer, kv, w, other, vram_mib)
            # k_min is None = метод вообще запрещает это окно, а факт в нём работает - провал
            if k_min is None or k_min > k_fact:
                ok = False
            cells.append(f"{k_min if k_min is not None else '>N'}@{other:.0f}")
        if not ok:
            fails += 1
        print(f"    {w:6d} | {k_fact:6d} | {', '.join(cells):28s} | "
              + ("РАСЧЁТ НЕ МЕШАЕТ ФАКТУ" if ok else
                 "РАСЧЁТ ЗАПРЕЩАЕТ РАБОЧИЙ КОНФИГ - МЕТОД НЕВЕРЕН"))
    print(f"    => {0 if fails else len(ladder)} из {len(ladder)} окон согласны с расчётом")
    return fails


def implied_other(total, per, n_layer, kv, ladder, vram_mib):
    """Обратная калибровка: какой «прочее» воспроизводит фактическую лестницу.

    Если на окне W работает K слоёв в RAM, а K-1 уже нет, то budget ∈ [GPU(K), GPU(K-1))
    и other = VRAM - KV(W) - GDN - budget даёт интервал. Это первичник, а не моя догадка
    про compute buffer. Непересечение интервалов = лестница выбрана НЕ по границе VRAM.
    """
    print("обратная калибровка: «прочее», при котором расчётная граница = фактический K:")
    print("    окно | K | веса GPU(K) | веса GPU(K-1) | budget МиБ | прочее МиБ от..до")
    lo_all, hi_all = [], []
    for w, k in ladder:
        kvm = kv["bytes_per_token"] * w / MIB
        cur = gpu_weights_mib(total, per, k)[0]
        prev = gpu_weights_mib(total, per, k - 1)[0]
        b_lo, b_hi = cur, prev
        hi_v = vram_mib - kvm - kv["gdn_mib_total"] - b_lo
        lo_v = vram_mib - kvm - kv["gdn_mib_total"] - b_hi
        lo_all.append(lo_v)
        hi_all.append(hi_v)
        print(f"    {w:6d} | {k:2d} | {cur:13.1f} | {prev:13.1f} | "
              f"[{b_lo:7.1f}..{b_hi:7.1f}) | {lo_v:6.1f} .. {hi_v:6.1f}")
    if lo_all and max(lo_all) <= min(hi_all):
        print(f"    => прочее для этой лестницы лежит в "
              f"[{max(lo_all):.1f} .. {min(hi_all):.1f}] МиБ")
        return {"pairs": ladder, "lo": max(lo_all), "hi": min(hi_all)}
    print("    => ИНТЕРВАЛЫ НЕ ПЕРЕСЕКАЮТСЯ: одним «прочее» лестницу не объяснить - "
          f"фактические K разбросаны по [{min(lo_all):.1f} .. {max(hi_all):.1f}] МиБ, "
          "то есть это выбор по скорости, а не граница VRAM")
    return {"pairs": ladder, "lo": min(lo_all), "hi": max(hi_all), "disjoint": True}


def layer_profile(per):
    """Какие слои тяжелее: ncmoe сдвигает ПЕРВЫЕ K, поэтому порядок слоёв важен."""
    by = {}
    for L, v in sorted(per.items()):
        by.setdefault(v["exp"], []).append(L)
    return [(e, ls) for e, ls in sorted(by.items(), reverse=True)]


def fmt_layers(ls, keep=14):
    return ",".join(str(i) for i in ls) if len(ls) <= keep else \
        ",".join(str(i) for i in ls[:keep]) + f",..(всего {len(ls)})"


def calc(path, windows, others, ncmoes, vram_mib, note="", ladder=None):
    ver, nt, nk, md, ts, ds, fsz, al = parse(path)
    if not sizes_from_offsets(ts, ds, fsz, path):
        return None
    total = sum(t["bytes"] for t in ts)
    per = per_layer(ts)
    n_layer = max(per) + 1
    exps = sorted(v["exp"] for v in per.values())
    exp_layer = exps[len(exps) // 2]
    kv = kv_and_gdn(md, ts)
    emb = sum(t["bytes"] for t in ts if not t["name"].startswith("blk.")) / MIB
    print(f"\n=== {pathlib.Path(path).name} {note}")
    print(f"файл {fsz/GIB:.3f} ГиБ, весов {total/MIB:.1f} МиБ ({total/GIB:.3f} ГиБ), "
          f"тензоров {nt}, GGUF v{ver}, слоёв {n_layer}, KV-слоёв {kv['kv_layers']}, "
          f"линейных (GDN) {kv['linear_layers']}")
    print(f"(а) expert на слой {exp_layer/MIB:.1f} МиБ (мин/макс по слоям "
          f"{exps[0]/MIB:.1f}/{exps[-1]/MIB:.1f}); вне-MoE на GPU "
          f"{(total-sum(per[L]['exp'] for L in per))/MIB:.1f} МиБ, из них "
          f"не-слоевые (embed+head) {emb:.1f}")
    print(f"(в) KV {kv['bpe']:.4f} Б/элемент: head_kv {kv['head_kv']}, key/val "
          f"{kv['key_len']}/{kv['val_len']} -> {kv['bytes_per_token']:.1f} Б/токен "
          f"({kv['bytes_per_token']/MIB*1024:.3f} КиБ/токен); GDN-state "
          f"{kv['gdn_mib_per_layer']:.5f} МиБ/слой x{kv['linear_layers']} = "
          f"{kv['gdn_mib_total']:.2f} МиБ на последовательность")
    print("(б) ncmoe -> МиБ весов на GPU:")
    row1 = "    K     |" + "".join(f"{k:>11d}" for k in ncmoes)
    row2 = "    GPU   |" + "".join(f"{gpu_weights_mib(total, per, k)[0]:>11.1f}" for k in ncmoes)
    print(row1)
    print(row2)
    prof = layer_profile(per)
    if len(prof) > 1:
        print("    профиль expert-байтов по слоям (ncmoe сдвигает ПЕРВЫЕ K, порядок важен):")
        for e, ls in prof:
            print(f"      {e/MIB:7.1f} МиБ/слой на {len(ls):2d} слоях: {fmt_layers(ls)}")
    else:
        print(f"    все {len(prof[0][1])} слоёв равной тяжести ({prof[0][0]/MIB:.1f} МиБ expert)")
    print("граница: веса <= VRAM - KV(окно) - GDN - прочее; VRAM %.0f МиБ" % vram_mib)
    res = {}
    for w in windows:
        line = ""
        res[w] = {}
        for other in others:
            kvm, budget, kmin, resv = boundary(total, per, n_layer, kv, w, other, vram_mib)
            res[w][other] = {"kvmib": kvm, "budget": budget, "kmin": kmin, "reserve_mib": resv}
            line += (f" | прочее {other:6.1f} -> ncmoe >= {kmin}, запас {resv:7.1f} МиБ"
                     if kmin is not None else
                     f" | прочее {other:6.1f} -> НЕ ВЛЕЗАЕТ даже при ncmoe={n_layer} "
                     f"(минимум {gpu_weights_mib(total, per, n_layer)[0]:.1f} > {budget:.1f})")
        print(f"  окно {w:6d}: KV {kvm:7.1f} МиБ{line}")
    nonexp = (total - sum(per[L]["exp"] for L in per)) / MIB
    print(f"отдельной строкой - где окно НЕ влезает даже при ncmoe={n_layer} (весь MoE в RAM):")
    print(f"    на GPU остаются только вне-MoE байты: {nonexp:.1f} МиБ; "
          f"предел KV = VRAM - GDN - прочее - {nonexp:.1f}")
    for other in others:
        room = vram_mib - kv["gdn_mib_total"] - other - nonexp
        t_max = room * MIB / kv["bytes_per_token"]
        verdict = ("ни одно из проверяемых окон сюда не упирается"
                   if t_max > max(windows) else f"окна выше {t_max:.0f} токенов НЕ ВЛЕЗАЮТ")
        print(f"    прочее {other:6.1f}: на KV {room:7.1f} МиБ = {t_max:9.0f} токенов "
              f"({t_max / 163840:.1f} от 163840) - {verdict}")
    cal = None
    if ladder:
        check_ladder(total, per, n_layer, kv, ladder, others, vram_mib)
        cal = implied_other(total, per, n_layer, kv, ladder, vram_mib)
    return {"file": pathlib.Path(path).name, "fsz_gib": fsz / GIB, "total_mib": total / MIB,
            "n_layer": n_layer, "exp_layer_mib": exp_layer / MIB, "kv": kv,
            "nonexp_on_gpu_mib": (total - sum(per[L]["exp"] for L in per)) / MIB,
            "gpu": {str(k): gpu_weights_mib(total, per, k)[0] for k in ncmoes},
            "layer_profile_mib": [[e / MIB, ls] for e, ls in prof],
            "ladder": [[w, k] for w, k in ladder], "calib": cal,
            "windows": {str(w): {str(o): r for o, r in v.items()} for w, v in res.items()}}


def selftest():
    """Саботаж-контроль меры.
    C1: expert-классификатор не путает MoE с shared MLP и router.
    C2: KV-слои гибрида = число слоёв с attn_k/attn_v, НЕ block_count (иначе 4x завысит).
    C3: GDN-state по формуле совпадает с живой строкой llama-bench (327.19 - 264.38 = 62.81).
    C4: KV на токен совпадает с живой строкой (264.38 МиБ при n_ctx 48128 = 5760.6 Б/токен).
    C5: выдуманный KV-квант падает, а не даёт нули; q4_0 = 0.5625 Б/элемент.
    C6: синтетический бюджет монотонен и не решает «влезает» при отрицательном бюджете.
    C8: разбор лестницы и профиль expert-байтов по слоям.
    C9: обратная калибровка «прочего» на синтетике с известным ответом [260..360].
    C10: саботаж-контроль краснеет, когда метод требует ncmoe больше фактически рабочего.
    """
    bad = 0
    mk = lambda n, b=1: {"name": n, "bytes": b, "dims": [1], "dtype": 11, "off": 0}
    for t, want in (("blk.3.ffn_down_exps.weight", True), ("blk.3.ffn_gate_exps.weight", True),
                    ("blk.3.ffn_down_shexp.weight", False), ("blk.3.ffn_gate_inp.weight", False),
                    ("blk.3.attn_k.weight", False), ("token_embd.weight", False)):
        if is_expert(mk(t)) != want:
            print(f"selftest: C1 классификатор ошибся на {t}"); bad += 1
    md = {"general.architecture": "qwen35moe", "qwen35moe.attention.head_count": 16,
          "qwen35moe.attention.head_count_kv": 2, "qwen35moe.attention.key_length": 256,
          "qwen35moe.attention.value_length": 256, "qwen35moe.block_count": 40,
          "qwen35moe.ssm.time_step_rank": 32, "qwen35moe.ssm.state_size": 128,
          "qwen35moe.ssm.group_count": 16, "qwen35moe.ssm.inner_size": 4096,
          "qwen35moe.ssm.conv_kernel": 4}
    ts = []
    for L in range(40):
        if (L + 1) % 4 == 0:                      # full attention, как full_attention_interval=4
            ts += [mk(f"blk.{L}.attn_q.weight"), mk(f"blk.{L}.attn_k.weight"),
                   mk(f"blk.{L}.attn_v.weight")]
        else:
            ts.append(mk(f"blk.{L}.attn_qkv.weight"))
        ts += [mk(f"blk.{L}.ffn_gate_exps.weight"), mk(f"blk.{L}.ffn_down_exps.weight")]
    k = kv_and_gdn(md, ts)
    if k["kv_layers"] != 10:
        print(f"selftest: C2 KV-слоёв {k['kv_layers']} != 10 (интервал 4 из 40)"); bad += 1
    if abs(k["bytes_per_token"] - 5760.0) > 1e-6:
        print(f"selftest: C4 KV на токен {k['bytes_per_token']:.1f} != 5760 (живой лог)"); bad += 1
    if abs(k["gdn_mib_total"] - 62.8125) > 0.02:
        print(f"selftest: C3 GDN-state {k['gdn_mib_total']:.3f} != 62.81 МиБ "
              "(живой лог: 327.19 - 264.38)"); bad += 1
    if abs(k["bytes_per_token"] * 48128 / MIB - 264.38) > 0.5:
        print(f"selftest: C4 не сходится с KV self size 264.38 МиБ при n_ctx 48128 - "
              f"получилось {k['bytes_per_token']*48128/MIB:.2f}"); bad += 1
    try:
        KV_TYPE_BLOCK["q4_99"]
        print("selftest: C5 выдуманный KV-квант не отвергнут"); bad += 1
    except KeyError:
        pass
    if abs(KV_TYPE_BLOCK["q4_0"][1] / KV_TYPE_BLOCK["q4_0"][0] - 0.5625) > 1e-12:
        print("selftest: C5 q4_0 не 0.5625 Б/элемент"); bad += 1
    per = {L: {"exp": 100 * MIB, "oth": 10 * MIB} for L in range(4)}
    tot = 4 * 110 * MIB
    g = [gpu_weights_mib(tot, per, k_)[0] for k_ in range(5)]
    if not all(g[i] > g[i + 1] for i in range(4)):
        print("selftest: C6 GPU-веса не убывают с ncmoe"); bad += 1
    # 4 слоя по 110 МиБ (expert 100 + прочее 10), всего 440: GPU(K) = 440 - 100*K
    if abs(g[2] - 240.0) > 1e-6 or abs(g[4] - 40.0) > 1e-6:
        print(f"selftest: C6 арифметика оффлоада неверна: g[2]={g[2]} g[4]={g[4]}"); bad += 1
    # C7: битый вход обязан упасть с причиной, а не выдать пустой результат
    tmp = pathlib.Path(r"E:\tmp\gguf_bad_probe.bin")
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(b"NOPE" + b"\0" * 4096)
    try:
        parse(tmp)
        print("selftest: C7 файл с чужой сигнатурой принят вместо отказа"); bad += 1
    except ValueError:
        pass
    finally:
        tmp.unlink(missing_ok=True)
    # C8: разбор лестницы и профиль слоёв (ncmoe идёт по ПЕРВЫМ K, порядок слоёв значим)
    if parse_ladder("65536=28, 98304=30") != [(65536, 28), (98304, 30)]:
        print(f"selftest: C8 parse_ladder дал {parse_ladder('65536=28, 98304=30')}"); bad += 1
    uneven = {0: {"exp": 200 * MIB}, 1: {"exp": 100 * MIB}, 2: {"exp": 100 * MIB}}
    if layer_profile(uneven) != [(200 * MIB, [0]), (100 * MIB, [1, 2])]:
        print(f"selftest: C8 layer_profile дал {layer_profile(uneven)}"); bad += 1
    # C9: обратная калибровка на синтетике. GPU(K) = 440 - 100K; VRAM 600, other 0,
    # факт K=2 -> budget ∈ [GPU(2), GPU(1)) = [240, 340) -> other ∈ [260, 360]
    skv = {"bytes_per_token": 0.0, "gdn_mib_total": 0.0}
    c = implied_other(tot, per, 4, skv, [(4096, 2)], 600.0)
    if abs(c["lo"] - 260.0) > 1e-6 or abs(c["hi"] - 360.0) > 1e-6:
        print(f"selftest: C9 implied_other дал [{c['lo']}..{c['hi']}] != [260..360]"); bad += 1
    # C10: саботаж-контроль обязан КРАСНЕТЬ, когда метод требует больше фактического K
    # (VRAM 250 -> бюджет 250 -> нужен K=2, а «факт» 1) и зелёным, когда факт не меньше
    if check_ladder(tot, per, 4, skv, [(4096, 1)], [0.0], 250.0) != 1:
        print("selftest: C10 метод требует K=2 при факте K=1, а вердикт не «провал»"); bad += 1
    if check_ladder(tot, per, 4, skv, [(4096, 3)], [0.0], 250.0) != 0:
        print("selftest: C10 факт K=3 >= расчётного 2, а вердикт не «согласен»"); bad += 1
    print("selftest: OK, классификация, KV-слои, GDN и сверка с живым логом проверены"
          if bad == 0 else f"selftest: ПРОВАЛ кейсов {bad}")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("gguf", nargs="?")
    ap.add_argument("--meta", action="store_true")
    ap.add_argument("--census", action="store_true")
    ap.add_argument("--calc", action="store_true")
    ap.add_argument("--windows", default="65536,98304,131072,163840")
    ap.add_argument("--others", default="614.4,675.0")
    ap.add_argument("--ncmoe", default="20,22,24,26,28,30,32,34")
    ap.add_argument("--vram", type=float, default=8192.0)
    ap.add_argument("--note", default="")
    ap.add_argument("--calib", default="",
                    help="фактическая лестница «65536=28,98304=30» - саботаж-контроль и "
                         "обратная калибровка «прочего»")
    ap.add_argument("--json", default=None)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.gguf:
        print("нужен путь к .gguf"); return 2
    try:
        return run(a)
    except (ValueError, EOFError, KeyError) as e:
        # битый вход обязан дать причину и rc=1, а не молча ноль или трейсбек
        print(f"НЕ РАСПАРСИТЬ {a.gguf}: {type(e).__name__}: {e}", file=sys.stderr)
        return 1


def run(a):
    if a.meta:
        ver, nt, nk, md, ts, ds, fsz, al = parse(a.gguf)
        for k, v in md.items():
            s = json.dumps(v, ensure_ascii=False)
            print(f"{k} = {s if len(s) <= 160 else s[:157] + '...'}")
        return 0
    if a.census:
        ver, nt, nk, md, ts, ds, fsz, al = parse(a.gguf)
        sizes_from_offsets(ts, ds, fsz, a.gguf)
        for k, d in sorted(census(ts).items()):
            print(f"[{k}] тензоров {d['n']}, байт {d['bytes']/GIB:.3f} ГиБ")
            for s, v in sorted(d["suf"].items(), key=lambda x: -x[1]["bytes"]):
                print(f"    {s:34s} x{v['n']:<6d} {v['bytes']/MIB:12.1f} МиБ")
        return 0
    if a.calc:
        r = calc(a.gguf, [int(x) for x in a.windows.split(",")],
                 [float(x) for x in a.others.split(",")],
                 [int(x) for x in a.ncmoe.split(",")], a.vram, a.note,
                 parse_ladder(a.calib))
        if a.json and r:
            pathlib.Path(a.json).write_text(json.dumps(r, ensure_ascii=False, indent=1),
                                            encoding="utf-8")
        return 0 if r else 1
    print("нужен --meta, --census или --calc"); return 2


if __name__ == "__main__":
    sys.exit(main())
