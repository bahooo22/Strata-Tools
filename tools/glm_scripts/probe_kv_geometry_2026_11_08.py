"""Геометрия KV по заголовку GGUF: сколько байт fp32-KV приходится на токен у конкретной модели.

Первичник кода, который эта мера сверяет:
  engine-stock/src/qwen35/q36_engine.cu:1457  per = (n_head_kv * head_dim * 2 * 4) * ctx * n_attn
  engine-stock/src/qwen35/q36_engine.cu:3837  const double kv_one = 45056.0   (байт на ячейку на сессию)
Парсер берём из стокового дерева, чтобы вывод не зависел от наших правок.

    python probe_kv_geometry_2026_11_08.py [model.gguf ...]
"""
from __future__ import annotations

import argparse
import pathlib
import sys

STOCK_TOOLS = pathlib.Path(r"C:\Projects\Strata-3060Ti\engine-stock\tools")
KV_ONE_IN_CODE = 45056  # байт/токен, зафиксированный движком в q36_engine.cu:3837
DEFAULT_MODELS = [
    r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf",
    r"D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf",
]


def num(md: dict, *keys: str) -> int | None:
    for k in keys:
        if k in md and isinstance(md[k], int):
            return md[k]
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("models", nargs="*", default=DEFAULT_MODELS)
    a = ap.parse_args()
    sys.path.insert(0, str(STOCK_TOOLS))
    try:
        from gguf_reader import GGUFFile  # noqa: PLC0415
    except ImportError as e:
        print(f"[FAIL] не импортирован стоковый парсер {STOCK_TOOLS}: {e}")
        return 1
    rc = 0
    for raw in a.models:
        path = pathlib.Path(raw)
        print(f"\n===== {path.name} =====")
        if not path.is_file():
            print("  !! файла нет")
            rc = 1
            continue
        try:
            g = GGUFFile(path)
        except Exception as e:  # noqa: BLE001 - битый заголовок и есть ответ
            print(f"  !! заголовок не читается: {e}")
            rc = 1
            continue
        md = g.metadata
        arch = md.get("general.architecture", "?")
        p = f"{arch}."
        blocks = num(md, p + "block_count")
        interval = num(md, p + "full_attention_interval")
        q_heads = num(md, p + "attention.head_count")
        kv_heads = num(md, p + "attention.head_count_kv")
        head_dim = num(md, p + "attention.key_length", p + "attention.value_length")
        mtp_layers = num(md, p + "nextn_predict_layers")
        print(f"  architecture={arch} block_count={blocks} full_attention_interval={interval}")
        print(f"  attention.head_count={q_heads} head_count_kv={kv_heads} key_length={head_dim} "
              f"nextn_predict_layers={mtp_layers}")
        if None in (blocks, interval, kv_heads, head_dim):
            print("  !! не хватает ключей геометрии — считать нельзя")
            rc = 1
            continue
        attn = blocks // interval
        with_mtp = attn + (mtp_layers or 0)
        row_bytes = 2 * kv_heads * head_dim * 4          # K и V, fp32
        print(f"  attention-слоёв {attn} (+MTP {mtp_layers or 0}) = слоёв с KV: {with_mtp}")
        print(f"  строка KV на токен: {2 * kv_heads * head_dim} значений x 4 Б = {row_bytes} Б/слой")
        per_tok_mtp = row_bytes * with_mtp
        per_tok_no_mtp = row_bytes * attn
        print(f"  fp32 KV на токен: {per_tok_mtp:,} Б со слоем MTP, {per_tok_no_mtp:,} Б без него "
              f"(в коде kv_one = {KV_ONE_IN_CODE:,})")
        if per_tok_mtp == KV_ONE_IN_CODE:
            print("  => постоянная движка 45056 совпадает: 11 слоёв с KV x 4096 Б")
        else:
            print(f"  => РАСХОЖДЕНИЕ с kv_one: {per_tok_mtp:,} против {KV_ONE_IN_CODE:,}")
        for ctx in (16384, 32768, 65536, 98304, 131072, 163840):
            print(f"     ctx {ctx:>6}: fp32 {ctx * per_tok_mtp / 2**20:8.1f} MiB | "
                  f"q4_0 {ctx * per_tok_mtp * 18 / 32 / 4 / 2**20:6.1f} MiB")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
