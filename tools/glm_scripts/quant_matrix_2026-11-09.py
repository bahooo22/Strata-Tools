#!/usr/bin/env python3
"""Матрица квантов по файлам модели против fmt-списков движка q36.

Зачем: «Strata умеет любые имеющиеся gguf» - это утверждение про ЧИСЛА, и мерка обязана
назвать для каждой роли фактический ggml-тип и список ядер, который его обслуживает.
Развязки в коде (снять с main:src/kernels/cuda/iq_kernels.cu):
  L.gu_type -> STRATA_GU_FMTS (native_expert_grouped: gate/up; нет типа -> exit "gate/up type %d")
  L.d_type  -> STRATA_D_FMTS  (down; нет типа -> exit "down type %d")
  decode    -> STRATA_MMVQ_FMTS (iq_mmvq; нет типа -> exit "type %d is not supported")
  dq/прогреть -> is_iq(), размер строки -> iq_row_bytes()
  token_embd/output -> embed_type_supported() = is_iq || bf16(30) || q6_K(14)
Всё остальное (attn_*, ssm_*, shared MLP `*shexp`, router) в iq_kernels.cu не диспетчится -
это путь ggml/native dense, и мерка честно помечает его как «вне проверки».

Нумерация типов: enum ggml_type закреплённого ggml.h (тот же GGML_TYPE_* движок видит как
шаблонный TY: Fmt<12>=vec_dot_q4_K, Fmt<23>=vec_dot_iq4_xs - совпадает). Байт на блок -
двумя первичными источниками: таблица block_elems/block_bytes в native_mmvq_weight_bytes()
и static_assert(sizeof(block_*) == ...) в ggml-common.h. Контроль, что id в файле читаются
без смещения, сверяет эти числа с фактическим bpw из разности offset'ов тензоров.

Запуск (только CPU, данные не читаются):
  python -X utf8 quant_matrix_2026-11-09.py
  python -X utf8 quant_matrix_2026-11-09.py --file <iq_kernels.cu в worktree>
"""
from __future__ import annotations

import argparse
import collections
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import gguf_expert_sizes as G  # noqa: E402

ENGINE = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti\engine")
LLAMA = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti\llama.cpp")
KERNEL = "src/kernels/cuda/iq_kernels.cu"
MMVQ = "src/kernels/cuda/native_mmvq.cu"
GGML_H = LLAMA / "ggml/include/ggml.h"
COMMON_H = LLAMA / "ggml/src/ggml-common.h"
# пути ядер переназначаются в main() при --file (worktree), чтобы таблица bpw и fmt-списки
# снимались с одной и той же редакции дерева
KERNEL_PATH = ENGINE / KERNEL
MMVQ_PATH = ENGINE / MMVQ

MODELS = [
    r"D:\Strata\models\Qwen3.6-35B-A3B-UD-IQ3_S.gguf",
    r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf",
    r"D:\Strata\models\HauhauCS\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf",
    r"D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-Q5_K_S.gguf",
    r"D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf",
    r"D:\Strata\models\Test\synthetic-qwen35moe-q4_0.gguf",
    r"D:\Strata\models\Test\synthetic-qwen35moe-q5_1.gguf",
]

# имя struct block_* -> ggml type id (по имени типа в enum: Q4_K -> block_q4_K)
BLOCK_BY_TYPE = {2: "block_q4_0", 3: "block_q4_1", 6: "block_q5_0", 7: "block_q5_1",
                 8: "block_q8_0", 9: "block_q8_1", 10: "block_q2_K", 11: "block_q3_K",
                 12: "block_q4_K", 13: "block_q5_K", 14: "block_q6_K", 16: "block_iq2_xxs",
                 17: "block_iq2_xs", 18: "block_iq3_xxs", 19: "block_iq1_s",
                 20: "block_iq4_nl", 21: "block_iq3_s", 22: "block_iq2_s", 23: "block_iq4_xs",
                 29: "block_iq1_m", 41: "block_q1_0", 42: "block_q2_0", 40: "block_nvfp4"}


def enum_map() -> dict:
    """GGML_TYPE_* = число из закреплённого ggml.h - источник и имён, и нумерации."""
    body = GGML_H.read_text(encoding="utf-8", errors="replace")
    seg = body.split("enum ggml_type {", 1)[1].split("};", 1)[0]
    out = {}
    for name, num in re.findall(r"GGML_TYPE_(\w+)\s*=\s*(\d+)", seg):
        out[int(num)] = name.lower()
    return out


def calc(expr: str) -> int:
    """Целочисленная арифметика + - * / со скобками из заголовка - без eval."""
    toks = re.findall(r"\d+|[+\-*/()]", expr)
    pos = 0

    def peek():
        return toks[pos] if pos < len(toks) else None

    def atom():
        nonlocal pos
        t = peek()
        if t == "(":
            pos += 1
            v = sum_()
            if peek() != ")":
                raise ValueError("скобка не закрыта")
            pos += 1
            return v
        pos += 1
        return int(t)

    def mul_():
        nonlocal pos
        v = atom()
        while peek() in ("*", "/"):
            op = toks[pos]
            pos += 1
            r = atom()
            v = v * r if op == "*" else int(v / r) if v >= 0 else -int(-v // r)
        return v

    def sum_():
        nonlocal pos
        v = mul_()
        while peek() in ("+", "-"):
            op = toks[pos]
            pos += 1
            r = mul_()
            v = v + r if op == "+" else v - r
        return v

    val = sum_()
    if pos != len(toks):
        raise ValueError("мусор после выражения")
    return val


def block_bytes() -> dict:
    """Байт на блок и значений в блоке - три первичных источника движка.

    1. iq_row_bytes() в iq_kernels.cu: `case N: return (n / D) * sizeof(block_X)` - делитель D
       и имя struct для всех типов, которые ядро вообще умеет размечать.
    2. native_mmvq_weight_bytes() в native_mmvq.cu: `case N: block_elems = A; block_bytes = B` -
       фактические числа для плотного пути (K-типы, q4_0/q5_x/q8_0/q2_0).
    3. static_assert(sizeof(block_X) == ...) в ggml-common.h - точный размер без padding там,
       где движок его зафиксировал (iq-типы; K-типов среди assert нет).

    Выражения assert считаются по #define из того же заголовка (QK_K=256, IQ3S_N_SCALE=QK_K/64),
    подстановка идёт в несколько проходов; в eval попадает только строка из цифр и + - * / ( ).
    Тип, где ни один источник не дал байт, печатается как «нет табличного» и расхождением не
    считается - контроль нужен для нумерации id, а не для полного покрытия списка."""
    text = COMMON_H.read_text(encoding="utf-8", errors="replace")
    const = {m.group(1): m.group(2).split("//")[0].strip()
             for m in re.finditer(r"^#define\s+([A-Z0-9_]+)\s+([0-9A-Za-z_/*+() -]+?)\s*$",
                                  text, re.M)}   # \s* нужен из-за CRLF: $ в Python не прыгает через \r
    sz = {"ggml_half": 2, "ggml_half2": 4, "ggml_fp16": 2, "uint8_t": 1, "int8_t": 1,
          "uint16_t": 2, "int16_t": 2, "uint32_t": 4, "int32_t": 4, "float": 4}

    def value(expr: str):
        e, unknown = expr, False

        def sub_sz(m):
            nonlocal unknown
            if m.group(1) in sz:
                return str(sz[m.group(1)])
            unknown = True
            return "0"

        e = re.sub(r"sizeof\(\s*(\w+)\s*\)", sub_sz, e)
        for _ in range(6):
            new = e
            for k, v in sorted(const.items(), key=lambda kv: -len(kv[0])):
                new = re.sub(r"\b%s\b" % re.escape(k), "(%s)" % v, new)
            if new == e:
                break
            e = new
        if unknown:
            return None
        try:
            return calc(e)
        except Exception:
            return None

    asserts = {}
    for m in re.finditer(r"static_assert\(\s*sizeof\((block_\w+)\)\s*==\s*([^,]+?)\s*,", text, re.S):
        n = value(m.group(2))
        if n:
            asserts[m.group(1)] = n
    if len(const) and not asserts:
        raise SystemExit("[МЕРКА СЛОМАНА] #define прочитаны, но ни один static_assert не вычислился")

    mm_text = MMVQ_PATH.read_text(encoding="utf-8", errors="replace")
    seg = mm_text.split("native_mmvq_weight_bytes", 1)[1]
    mm = {int(t): (int(b), int(a)) for t, a, b in
          re.findall(r"case (\d+):\s*block_elems = (\d+);\s*block_bytes = (\d+);", seg)}

    out = {}
    k_text = KERNEL_PATH.read_text(encoding="utf-8", errors="replace").split("size_t iq_row_bytes", 1)
    body = k_text[1].split("default:", 1)[0] if len(k_text) > 1 else ""
    for t, d, name in re.findall(r"case (\d+):\s*return \(size_t\) \(n / (\d+)\) \* sizeof\((block_\w+)\)", body):
        t, d = int(t), int(d)
        got = mm.get(t)
        b, qk, src = (got[0], got[1], "native_mmvq") if got else (asserts.get(name), d, "static_assert")
        if b:
            out[t] = {"bytes": b, "qk": qk, "struct": name, "src": src}
    for t, (b, qk) in mm.items():                      # плотные типы без case в iq_row_bytes
        out.setdefault(t, {"bytes": b, "qk": qk, "struct": BLOCK_BY_TYPE.get(t, "?"),
                           "src": "native_mmvq"})
    return out


def src(rev: str, file: str | None, path: str) -> str:
    if file and path == KERNEL:
        return pathlib.Path(file).read_text(encoding="utf-8", errors="replace")
    out = subprocess.run(["git", "-C", str(ENGINE), "show", f"{rev}:{path}"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    if out.returncode != 0:
        raise SystemExit(f"[FAIL] git show {rev}:{path}: {out.stderr.strip()[:200]}")
    return out.stdout


def lists(text: str, mm_text: str) -> dict:
    """Обе редакции каждого X-макроса (#ifdef STRATA_Q6K_EXPERTS / #else) отдельными ключами.

    Плотные роли (attn/ssm/shared/embed) в iq_kernels.cu не обслуживаются: их decode-путь -
    switch(ggml_type) в native_mmvq.cu, где Q4_K/Q5_K/Q6_K/Q8_0 идут своими ядрами, а не через
    iq_mmvq. Проверять их по STRATA_MMVQ_FMTS - значит выдумывать отсутствующую поддержку,
    поэтому список берём оттуда, куда реально идёт диспетч."""
    res = collections.defaultdict(list)
    for m in re.finditer(r"#define\s+(STRATA_\w*FMTS)\([^)]*\)\s*(X\([^\n]*)", text):
        res[m.group(1)].append({int(x) for x in re.findall(r"X\((\d+)\)", m.group(2))})
    seg = text.split("bool is_iq(int t)")
    iq = {int(x) for x in re.findall(r"t == (\d+)", seg[1][:900])} if len(seg) > 1 else set()
    seg2 = text.split("size_t iq_row_bytes")
    rb = set()
    if len(seg2) > 1:
        body = seg2[1].split("default:", 1)[0]     # весь switch, а не первые 1200 символов
        rb = {int(x) for x in re.findall(r"case (\d+):", body)}
    fmt = {int(x) for x in re.findall(r"template<>\s*struct\s*Fmt<(\d+)>", text)}
    fmt |= {int(x) for x in re.findall(r"STRATA_TQP_FMT\((\d+)\)", text)}
    # native_mmvq: диспетч плотных весов, второй switch (после "void native_mmvq(")
    dsp = mm_text.split("void native_mmvq(", 1)[1].split("switch (ggml_type)", 1)[1]
    nmm = {int(x) for x in re.findall(r"case (\d+):", dsp.split("default:", 1)[0])}
    return {"GU": set().union(*res["STRATA_GU_FMTS"]) if res["STRATA_GU_FMTS"] else set(),
            "D": set().union(*res["STRATA_D_FMTS"]) if res["STRATA_D_FMTS"] else set(),
            "MMVQ": set().union(*res["STRATA_MMVQ_FMTS"]) if res["STRATA_MMVQ_FMTS"] else set(),
            "native_mmvq": nmm,
            "per_variant": {k: [sorted(v) for v in vs] for k, vs in res.items()},
            "is_iq": iq, "row_bytes": rb, "Fmt": fmt}


def base(suf: str) -> str:
    for x in (".q_weight", ".weight"):
        if suf.endswith(x):
            return suf[: -len(x)]
    return suf


_ROLES: dict = {}


def roles(path: str) -> dict:
    if path in _ROLES:                     # заголовок GGUF читается один раз на файл
        return _ROLES[path]
    ver, nt, nk, md, ts, data_start, fsz, align = G.parse(path)
    ok = G.sizes_from_offsets(ts, data_start, fsz, path)
    by: dict = collections.defaultdict(collections.Counter)
    bpw: dict = {}
    for t in ts:
        b = base(G.suffix(t["name"]))
        if t["name"].endswith(".weight"):
            by[b][t["dtype"]] += 1
            n = G.elems(t["dims"])
            if n:
                bpw.setdefault(b + "|" + str(t["dtype"]), 8 * t["bytes"] / n)
    r = {"ok": ok, "by": dict(by), "bpw": bpw, "ver": ver, "nt": nt,
         "quant": md.get("general.quantization_version"),
         "file_type": md.get("general.file_type"),
         "arch": md.get("general.architecture", "?")}
    _ROLES[path] = r
    return r


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rev", default="main")
    ap.add_argument("--file", help="iq_kernels.cu из worktree вместо git-ревизии")
    a = ap.parse_args()

    global KERNEL_PATH, MMVQ_PATH
    if a.file:
        KERNEL_PATH = pathlib.Path(a.file)
        MMVQ_PATH = KERNEL_PATH.parent / "native_mmvq.cu"
    names, bb = enum_map(), block_bytes()
    text = src(a.rev, a.file, KERNEL)
    mm = (pathlib.Path(a.file).parent / "native_mmvq.cu").read_text(encoding="utf-8", errors="replace") \
        if a.file else src(a.rev, None, MMVQ)
    L = lists(text, mm)
    print(f"источник ядер: {a.file or 'git ' + a.rev + ':' + KERNEL}")
    for k, vs in sorted(L["per_variant"].items()):
        for i, v in enumerate(vs):
            print(f"  {k} редакция {i}: {len(v)} fmt: {' '.join(map(str, v))}")
    print(f"  native_mmvq (плотные роли): {len(L['native_mmvq'])}: "
          f"{' '.join(map(str, sorted(L['native_mmvq'])))}")
    print(f"  Fmt<N> определено: {len(L['Fmt'])}: {' '.join(map(str, sorted(L['Fmt'])))}")
    print(f"  is_iq():          {len(L['is_iq'])}: {' '.join(map(str, sorted(L['is_iq'])))}")
    print(f"  iq_row_bytes():   {len(L['row_bytes'])}: {' '.join(map(str, sorted(L['row_bytes'])))}")
    embed = L["is_iq"] | {30, 14}
    print(f"  embed_type_supported() = is_iq + bf16(30) + q6_K(14)")

    EXPERT = {"ffn_gate_exps": "GU", "ffn_up_exps": "GU", "ffn_down_exps": "D"}
    DENSE_SKIP = {0, 30}      # f32/bf16: не квант, mmvq их не берёт
    miss, seen = collections.defaultdict(list), collections.defaultdict(collections.Counter)
    for p in MODELS:
        if not pathlib.Path(p).exists():
            print(f"\n[НЕТ ФАЙЛА] {p}")
            continue
        info = roles(p)
        print(f"\n=== {pathlib.Path(p).name}  v{info['ver']} тензоров={info['nt']} "
              f"file_type={info['file_type']} КОНТРОЛЬ_МЕРЫ={'ok' if info['ok'] else 'НЕ СОШЛОСЬ'}")
        for role in sorted(info["by"]):
            dts = sorted(info["by"][role])
            cells = " ".join(f"{names.get(d, '?')}({d})x{info['by'][role][d]}" for d in dts)
            if role in EXPERT:
                tag, need = EXPERT[role], L[EXPERT[role]]
            elif role in ("token_embd", "output"):
                tag, need = "embed", embed
            elif role.endswith("_inp") or role.endswith("_norm") or all(d in DENSE_SKIP for d in dts):
                tag, need = "не ядро", None
            else:
                tag, need = "mmvq", L["native_mmvq"]
            marks = []
            for d in dts:
                if need is None or d in DENSE_SKIP and tag == "mmvq":
                    continue
                if d not in need:
                    marks.append(f"НЕТ В {tag}")
                if tag in ("GU", "D"):
                    if d not in L["is_iq"]:
                        marks.append("НЕТ В is_iq")
                    if d not in L["row_bytes"]:
                        marks.append("НЕТ В row_bytes")
                seen[role][d] += 1
            if marks:
                for m in sorted(set(marks)):
                    miss[pathlib.Path(p).name].append(f"{role}: {m}")
            print(f"  {role:24s} [{tag:8s}] {cells}" + (f"   <== {sorted(set(marks))}" if marks else ""))

    print("\n=== контроль: id против фактического bpw и табличных байт/блок из движка ===")
    print(f"    таблица: {len(bb)} типов (native_mmvq_weight_bytes / static_assert в ggml-common.h)")
    bad = 0
    shown = set()
    for p in MODELS:
        if not pathlib.Path(p).exists():
            continue
        info = roles(p)
        for k, got in info["bpw"].items():
            role, _, ds = k.partition("|")
            d = int(ds)
            if d in shown:
                continue
            shown.add(d)
            rec = bb.get(d)
            want = None if rec is None else 8 * rec["bytes"] / rec["qk"]
            flag = "нет табличного" if want is None else ("ok" if abs(got - want) < 0.01 else "РАСХОЖДЕНИЕ")
            if flag == "РАСХОЖДЕНИЕ":
                bad += 1
            print(f"  {names.get(d, '?'):9s} id={d:3d} "
                  f"{(rec or {}).get('struct', BLOCK_BY_TYPE.get(d, '?')):15s} "
                  f"bytes={(rec or {}).get('bytes', '-'):>4} qk={(rec or {}).get('qk', '-'):>4} "
                  f"{(rec or {}).get('src', '-'):<14} "
                  f"bpw_табл={'-' if want is None else format(want, '.4f')} "
                  f"bpw_факт({role})={got:7.4f}  {flag}")
    print(f"расхождений: {bad}")

    print("\n=== ЧЕГО НЕ ХВАТАЕТ ===")
    if not miss:
        print("  пусто: все типы MoE-ролей и эмбеддингов во всех файлах закрыты списками main")
    for f, items in miss.items():
        print(f"  {f}")
        for i in sorted(set(items)):
            print(f"    - {i}")
    return 1 if miss else 0


if __name__ == "__main__":
    raise SystemExit(main())
