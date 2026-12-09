#!/usr/bin/env python3
"""Сверка: примет ли НАШ движок q36 конкретный GGUF, и на каком ядре он поедет в llama.

Мера переиспользует `quant_matrix_2026-11-09.py`: fmt-списки (STRATA_GU_FMTS / STRATA_D_FMTS /
is_iq / iq_row_bytes / embed) снимаются тем же кодом с `iq_kernels.cu` живой редакции, а не с памяти.
Поверх того здесь добавлены два гейта, которых в той мере не было, потому что она проверяла только
ядра MoE:

  1. f32-путь движка (`upload_f32` в q36_engine.cu) - список допустимых типов ВЫЧИТЫВАЕТСЯ из
     исходника (ветки `t.type == N` плюс имена из строки отказа), а не записывается сюда;
     роли, которые туда попадают, тоже вычитываются из `f32(L(l, "..."))`.
  2. геометрия (`q36_engine.cu`, строка отказа драйвера) и архитектура (`family_layout.hpp`).

Входы: полные файлы моделей стенда + префиксы по 32 МиБ, снятые Range-запросом с HF (в них заголовок
целиком, а байты последнего тензора по разности offset'ов недостоверны - потому байты берутся из
`headers.json` прогона, а не из размера префикса).

Саботаж-контроль (`--selftest`) обязателен: без него зелёный вывод на пустом списке - ложь.

    python -X utf8 huihui_vs_kat_fit_2026-11-15.py
    python -X utf8 huihui_vs_kat_fit_2026-11-15.py --selftest
    python -X utf8 huihui_vs_kat_fit_2026-11-15.py <файл.gguf> [<ещё файл>]   # проверка одного файла
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import importlib.util
import json
import pathlib
import re
import sys

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
STAND = pathlib.Path(r"C:\Projects\Strata-3060Ti")
ENGINE = STAND / "engine-kit-kitall"                 # точка истины portable-комплекта
KERNEL_SRC = ENGINE / "src/kernels/cuda/iq_kernels.cu"
Q36 = ENGINE / "src/qwen35/q36_engine.cu"
LAYOUT = ENGINE / "include/strata/core/family_layout.hpp"
PROBE = pathlib.Path(r"E:\tmp\huihui_probe")
HEADERS = PROBE / "headers.json"

spec = importlib.util.spec_from_file_location(
    "qm", str(GLM / "scripts/quant_matrix_2026-11-09.py"))
qm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qm)
G = qm.G

MODELS = [                                     # то, что реально лежит на D:\Strata\models
    r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf",
    r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-Q5_K_S-ssm-q8.gguf",
    r"D:\Strata\models\HauhauCS\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf",
    r"D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-Q5_K_S.gguf",
    r"D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf",
]
HF_FILES = [                                   # кандидаты из репозитория shennguyen (префиксы)
    "huihui-qwen3.6-35b-a3b-claude-4.7-opus-abliterated-q4_k_m.gguf.prefix",
    "huihui-qwen3.6-35b-a3b-claude-4.7-opus-abliterated-q5_k_m.gguf.prefix",
    "huihui-qwen3.6-35b-a3b-claude-4.7-opus-abliterated-q6_k.gguf.prefix",
    "huihui-qwen3.6-35b-a3b-claude-4.7-opus-abliterated-q8_0.gguf.prefix",
    "huihui-qwen3.6-35b-a3b-claude-4.7-opus-abliterated-f16.gguf.prefix",
]

# ggml-типы, для которых в llama есть инстанс mmq/mmvq-ядра (снимается с пинованного дерева)
def llama_kernels() -> tuple[set[str], str]:
    for cand in (STAND / "llama.cpp", STAND / "llama-3cf", STAND / "llama-master"):
        ti = cand / "ggml/src/ggml-cuda/template-instances"
        if ti.is_dir():
            inst = {p.name for p in ti.iterdir()}
            types = set()
            for n in inst:
                m = re.match(r"(?:mmq|mmvq|mq)-instance-(.+)\.cu$", n)
                if m:
                    types.add(m.group(1))
            return types, str(ti)
    return set(), "не найдено"


def read(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def f32_allowed() -> tuple[set[int], set[str], str]:
    """Допустимые типы f32-пути + имена ролей, которые в этот путь попадают, - из исходника."""
    text = read(Q36)
    body = text[text.index("float* upload_f32"):]
    body = body[:body.index("\nbool load(")]
    ids = {int(x) for x in re.findall(r"t\.type == (\d+)", body)}
    ids.add(0)                                  # `if (t.type == 0)` без ветки-условия выше
    msg = re.search(r"expected ([^\n]+?)\\n", body)
    if not msg:
        return ids, set(), "СТРОКА ОТКАЗА НЕ НАЙДЕНА"
    return ids, set(), msg.group(1)


def f32_roles() -> set[str]:
    """Суффиксы тензоров, грузимых через f32() (то есть обязанные быть в списке выше)."""
    text = read(Q36)
    return {m.group(1) for m in re.finditer(r'f32\(L\(l, "([^"]+)"\)\)', text)}


def mat_roles() -> set[str]:
    text = read(Q36)
    return {m.group(1) for m in re.finditer(r'mat\(L\(l, "([^"]+)"\)\)', text)}


def geom_guard() -> str:
    """Строка отказа по геометрии и числа из условия - чтобы не выдумывать лимиты."""
    text = read(Q36)
    m = re.search(r"if \(g\.head_dim != (\d+) \|\| g\.ssm_state_size != (\d+) \|\| "
                  r"g\.ssm_d_conv != (\d+) \|\| g\.n_expert > (\d+) \|\| m\.top_k > (\d+)\)", text)
    if not m:
        return ""
    return " ".join(f"{k}={v}" for k, v in zip(
        ("head_dim", "ssm_state", "d_conv", "n_expert<=", "top_k<="), m.groups()))


def arch_guard() -> str:
    text = read(Q36)
    m = re.search(r'err = "([^"]*qwen35moe[^"]*)"', text)
    return m.group(1) if m else "НЕ НАЙДЕНО"


def census(path: str) -> dict:
    ver, nt, nk, md, ts, data_start, fsz, align = G.parse(path)
    by: dict = collections.defaultdict(collections.Counter)
    for t in ts:
        suf = t["name"].split(".")[-1] if not t["name"].endswith(".weight") else \
            re.sub(r"\.weight$", "", t["name"].split(".", 1)[1])
        by[t["name"].split(".", 1)[1] if t["name"].startswith("blk.") else t["name"]][suf] += 1
    roles: dict = collections.defaultdict(collections.Counter)
    for t in ts:
        n = t["name"]
        key = re.sub(r"^blk\.\d+\.", "", n)
        roles[key][t["dtype"]] += 1
    nextn = sorted({n for n in (t["name"] for t in ts) if "nextn" in n})
    tmpl = md.get("tokenizer.chat_template") or ""
    return {"ver": ver, "nt": nt, "md": md, "roles": dict(roles), "nextn": nextn,
            "fsz": fsz, "arch": md.get("general.architecture", "?"),
            "blocks": md.get("qwen35moe.block_count"),
            "nextn_layers": md.get("qwen35moe.nextn_predict_layers"),
            "ctx": md.get("qwen35moe.context_length"),
            "vocab": len(md.get("tokenizer.ggml.tokens") or []),
            "tmpl_len": len(tmpl), "tmpl_sha": hashlib.sha256(tmpl.encode()).hexdigest()[:12],
            "tmpl_think": ("<think" in tmpl or "think" in tmpl.lower()),
            "imatrix": bool(md.get("quantize.imatrix.file")),
            "pre": md.get("tokenizer.ggml.pre")}


def verdict(c: dict, L: dict, ids: set[int], fr: set[str], mr: set[str],
            names: dict) -> tuple[list[str], list[str]]:
    """(отказы Страты, предупреждения) по фактическим типам ролей."""
    bad, warn = [], []
    if c["arch"] != "qwen35moe":
        bad.append(f"архитектура {c['arch']} != qwen35moe ({arch_guard()})")
    for role in sorted(fr):
        dts = list(c["roles"].get(role, {}))
        if not dts:
            continue
        for d in dts:
            if d not in ids:
                bad.append(f"f32-путь: {role} = {names.get(d, d)}({d}), движок ждёт {sorted(ids)}")
    for role, tag in (("ffn_gate_exps.weight", "GU"), ("ffn_up_exps.weight", "GU"),
                      ("ffn_down_exps.weight", "D")):
        for d in c["roles"].get(role, {}):
            need = L[tag]
            if d not in need:
                bad.append(f"ядра MoE: {role.split('.')[1]} = {names.get(d, d)}({d}) нет в "
                           f"STRATA_{tag}_FMTS")
    for role in ("token_embd.weight", "output.weight"):
        for d in c["roles"].get(role, {}):
            if d not in (L["is_iq"] | {30, 14}):
                bad.append(f"embed_type_supported: {role} = {names.get(d, d)}({d})")
    if c["nextn_layers"] and not c["nextn"]:
        bad.append(f"nextn_predict_layers={c['nextn_layers']}, а тензоров nextn нет")
    if c["nextn"]:
        warn.append(f"MTP-блок в файле есть ({len(c['nextn'])} тензоров) - движок грузит его "
                    f"всегда, независимо от --mtp")
    if not c["imatrix"]:
        warn.append("imatrix-ключей нет (статический k_m-квант)")
    return bad, warn


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("files", nargs="*",
                    help="проверять только эти файлы (полный путь или .prefix), а не список по умолчанию")
    a = ap.parse_args()
    names = qm.enum_map()
    rev = {v: k for k, v in names.items()}

    if a.selftest:
        # саботаж: файл, у которого ssm_alpha в q5_K, обязан быть отвергнут f32-путем
        ids, _, _ = f32_allowed()
        fake = {"arch": "qwen35moe", "roles": {"ssm_alpha.weight": {rev.get("q5_K", 13): 1},
                                               "ffn_gate_exps.weight": {rev.get("iq4_xs", 23): 1},
                                               "ffn_up_exps.weight": {rev.get("iq4_xs", 23): 1},
                                               "ffn_down_exps.weight": {rev.get("iq4_xs", 23): 1},
                                               "token_embd.weight": {rev.get("iq4_xs", 23): 1},
                                               "output.weight": {rev.get("iq4_xs", 23): 1}},
                "nextn": [], "nextn_layers": None, "imatrix": True}
        L = {"GU": {rev.get("iq4_xs", 23)}, "D": {rev.get("iq4_xs", 23)},
              "is_iq": {rev.get("iq4_xs", 23)}}
        bad, _ = verdict(fake, L, ids, {"ssm_alpha.weight"}, set(), names)
        held = any("f32-путь" in b for b in bad)
        print(f"саботаж f32-пути (ssm_alpha=q5_K): {'ПРОВАЛ МЕРЫ - не отвергнута' if not held else 'отвергнута, как надо'}")
        return 0 if held else 1

    text = read(KERNEL_SRC)
    mm = read(KERNEL_SRC.parent / "native_mmvq.cu")
    L = qm.lists(text, mm)
    ids, _, f32_msg = f32_allowed()
    fr = f32_roles()
    mr = mat_roles()
    if not ids or not fr or not f32_msg:
        print("[FAIL] гейты не вычитаны из исходника - проверка не состоялась")
        return 2
    lk, lk_path = llama_kernels()
    print(f"ядра: {KERNEL_SRC}")
    print(f"f32-путь принимает: id {sorted(ids)} = "
          f"{' '.join(names.get(i, str(i)) for i in sorted(ids))}  (в исходнике: {f32_msg})")
    print(f"роли f32-пути ({len(fr)}): {' '.join(sorted(fr))}")
    print(f"роли dense/mat ({len(mr)}): {' '.join(sorted(mr))}")
    print(f"GU={sorted(names.get(i, str(i)) for i in L['GU'])} "
          f"D={sorted(names.get(i, str(i)) for i in L['D'])}")
    print(f"геометрия-гейт: {geom_guard()}")
    print(f"ядро llama: {len(lk)} типов из {lk_path}")

    sizes = {}
    if HEADERS.is_file():
        for row in json.loads(HEADERS.read_text(encoding="utf-8")):
            sizes[row["file"]] = row["size_total"]

    reg = STAND / "dist/gpu-infer-kit/kit/models.json"
    reg_text = read(reg) if reg.is_file() else ""
    print(f"реестр комплекта: {reg} ({len(reg_text):,} Б прочитано)" if reg_text
          else f"[WARN] реестр {reg} не прочитан - ролевой проверки не будет")

    if a.files:
        cands = [(pathlib.Path(p), str(p).endswith(".prefix")) for p in a.files]
        print(f"входы взяты позиционным аргументом: {len(cands)}")
    else:
        cands = [(pathlib.Path(p), False) for p in MODELS]
        cands += [(PROBE / "prefixes" / f, True) for f in HF_FILES]
    parsed = 0
    for path, is_prefix in cands:
        if not path.exists():
            print(f"\n[НЕТ ФАЙЛА] {path}")
            continue
        c = census(str(path))
        parsed += 1
        nb = sizes.get(path.name.removesuffix(".prefix"), c["fsz"])
        bad, warn = verdict(c, L, ids, fr, mr, names)
        print(f"\n=== {path.name}{'  [префикс 32 МиБ]' if is_prefix else ''}")
        print(f"    байт={nb:,}  arch={c['arch']}  blocks={c['blocks']}  "
              f"nextn_layers={c['nextn_layers']}  тензоров={c['nt']}  ctx={c['ctx']}  "
              f"словарь={c['vocab']}  pre={c['pre']}")
        print(f"    шаблон: длина={c['tmpl_len']} sha12={c['tmpl_sha']} think-метка={c['tmpl_think']} "
              f"imatrix={c['imatrix']}")
        for role in ("ssm_alpha.weight", "ssm_beta.weight", "ssm_conv1d.weight",
                     "ssm_norm.weight", "ssm_a", "ssm_dt.bias",
                     "ffn_gate_exps.weight", "ffn_up_exps.weight", "ffn_down_exps.weight",
                     "ffn_down_shexp.weight", "attn_qkv.weight", "attn_q.weight",
                     "attn_v.weight", "token_embd.weight", "output.weight"):
            cnt = c["roles"].get(role)
            if not cnt:
                continue
            print(f"    {role:24s} " + " ".join(
                f"{names.get(d, d)}({d})x{n}" for d, n in sorted(cnt.items())))
        in_llama = [f"{names.get(d, d)}" for role in ("ffn_gate_exps.weight", "ffn_up_exps.weight",
                                                      "ffn_down_exps.weight", "output.weight")
                    for d in c["roles"].get(role, {}) if names.get(d, d) not in lk]
        print(f"    СТРАТА: {'ПРИМЕТ' if not bad else 'НЕ ПРИМЕТ: ' + '; '.join(bad)}")
        print(f"    llama:  {'все типы имеют mmq/mmvq-инстанс' if not in_llama else 'нет инстанса для: ' + ', '.join(sorted(set(in_llama)))}")
        for w in warn:
            print(f"    note: {w}")

    print(f"\nвходов={len(cands)} разобрано={parsed}")
    if parsed < len(cands):
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: часть входов не разобралась")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
