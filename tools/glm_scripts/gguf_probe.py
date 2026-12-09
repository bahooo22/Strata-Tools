"""Зонд GGUF-заголовка: архитектура, MTP-блок, параметры KV и размер пула экспертов.

Весов не читает — только метаданные и имена тензоров (tools/gguf_reader.py из Strata).

Запуск (из корня Strata, чтобы импортировался gguf_reader):
    .venv\\Scripts\\python.exe E:\\...\\glm\\scripts\\gguf_probe.py D:\\Strata\\models\\llmfan46\\file.gguf
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, r"E:\eXample\Documents\Source\Github\Fork\Strata\tools")
from gguf_reader import GGUFFile  # noqa: E402


def human(n: float) -> str:
    return f"{n / 2**30:.2f} GiB" if n >= 2**30 else f"{n / 2**20:.1f} MiB"


def main() -> int:
    for raw in sys.argv[1:]:
        path = pathlib.Path(raw)
        print(f"\n===== {path.name} =====")
        if not path.is_file():
            print("  ФАЙЛ НЕ НАЙДЕН")
            continue
        print(f"  размер файла: {path.stat().st_size:,} байт ({human(path.stat().st_size)})")
        try:
            g = GGUFFile(path)
        except Exception as e:  # noqa: BLE001 - заголовок битый: это и есть ответ
            print(f"  заголовок не читается: {e}")
            continue

        md = g.metadata
        arch = md.get("general.architecture", "?")
        print(f"  general.architecture: {arch}   тензоров: {len(g.tensors)}   GGUF v{g.version}")
        for key in ("general.name", "general.quantization_version", "qwen35moe.attention.length",
                    "qwen35moe.block_count", "qwen35moe.embedding_length", "qwen35moe.full_attention_interval",
                    "qwen35moe.attention.num_kv_heads", "qwen35moe.attention.key_length",
                    "qwen35moe.expert_count", "qwen35moe.expert_used_count", "tokenizer.ggml.eos_token_id"):
            if key in md:
                print(f"  {key} = {md[key]}")

        #attention-слои: сколько раз на блок приходится полное внимание
        prefix = arch + "."
        blocks = md.get(prefix + "block_count", 0)
        interval = md.get(prefix + "full_attention_interval", 1) or 1
        kv_heads = md.get(prefix + "attention.head_count_kv", 0) or md.get(prefix + "attention.num_kv_heads", 0)
        head_dim = md.get(prefix + "attention.key_length", 0)
        q_heads = md.get(prefix + "attention.head_count", 0)
        attn_layers = max(1, round(blocks / interval)) if blocks else 0
        print(f"  слоёв всего {blocks}, из них внимания {attn_layers} (interval {interval}), "
              f"Q-голов {q_heads}, KV-голов {kv_heads}, head_dim {head_dim}")
        if attn_layers and kv_heads and head_dim:
            per_token = attn_layers * 2 * kv_heads * head_dim
            print(f"  KV на токен: fp32 {per_token * 4:,} B, fp16 {per_token * 2:,} B, q8 {per_token:,} B")
            for ctx in (2048, 20480, 32768, 40960):
                print(f"    ctx {ctx:>6}: fp32 {human(ctx * per_token * 4)} | "
                      f"fp16 {human(ctx * per_token * 2)} | q8 {human(ctx * per_token)}")

        mtp = {k: v for k, v in md.items() if "nextn" in k or "mtp" in k.lower()}
        print(f"  MTP/nextn-ключей метаданных: {len(mtp)}" + (f" -> {mtp}" if mtp else " (блока драфтов нет)"))

        def nbytes(t) -> int:
            b = t.expected_bytes()
            if b is not None:
                return b
            per_elem = {"f32": 4, "f16": 2, "bf16": 2}.get(t.type_name)
            return t.elements * per_elem if per_elem else 0

        expert_key = ("exps", "expert", ".ffn_gate_", ".ffn_up_", ".ffn_down_")
        experts = [t for t in g.tensors if any(k in t.name for k in expert_key)
                   and "shared" not in t.name]
        expert_bytes = sum(nbytes(t) for t in experts)
        total_bytes = sum(nbytes(t) for t in g.tensors)
        print(f"  экспертных тензоров: {len(experts)}, вес {human(expert_bytes)} "
              f"(это живёт в RAM/на SSD, не в VRAM)")
        print(f"  все тензоры: {human(total_bytes)}, плотная часть (внимание, embedding, shared): "
              f"{human(total_bytes - expert_bytes)}")
        biggest = sorted(g.tensors, key=lambda t: -nbytes(t))[:4]
        for t in biggest:
            print(f"    {t.name}  {t.type_name}  {t.shape}  {human(nbytes(t))}")
        strata_verdict(g)
    return 0


# ---- вердикт движка: какие кванты экспертов берут нативные grouped-ядра Strata
# списки взяты из src/kernels/cuda/iq_kernels.cu (STRATA_GU_FMTS / STRATA_D_FMTS, строки 844-853);
# числовые id там свои (12=Q4_K, 13=Q5_K, 14=Q6_K, 20=IQ4_NL, 23=IQ4_XS), поэтому сопоставляем по имени
GU_TYPES = {"IQ2_XXS", "IQ2_XS", "IQ3_XXS", "IQ3_S", "IQ2_S", "IQ4_XS", "IQ1_M", "Q2_0",
            "Q4_K", "Q5_K", "Q5_0", "Q4_0", "Q4_1", "Q8_0", "NVFP4", "Q6_K"}
D_TYPES = {"IQ4_NL", "IQ4_XS", "Q2_0", "Q5_1", "Q5_0", "Q4_0", "Q4_1", "Q8_0", "Q5_K", "NVFP4", "Q6_K"}
# Q6_K в обоих списках только при STRATA_Q6K_EXPERTS=ON; в CMakeLists.txt:106 этот флаг включён по умолчанию,
# то есть наша сборка именно такая. Down-проекция в Q4_K не скомпилирована ни при каком флаге.


def strata_verdict(g: GGUFFile) -> None:
    """Разбор по слоям: берёт ли ядра gate/up и down. Печатает самый ранний отказавший слой."""
    arch = g.metadata.get("general.architecture", "?")
    if arch != "qwen35moe":
        print(f"  Strata: не берёт архитектуру {arch} (движок q36 работает только с qwen35moe)")
        return
    ty: dict[int, dict[str, str]] = {}
    for t in g.tensors:
        for part in ("gate_exps", "up_exps", "down_exps"):
            if t.name.endswith(f"ffn_{part}.weight"):
                ty.setdefault(int(t.name.split(".")[1]), {})[part] = t.type_name
    combos = sorted({(r["gate_exps"], r["down_exps"]) for r in ty.values()})
    print(f"  пары квантов экспертов (gate/up, down): {combos}")
    f32_tails = ("attn_norm.weight", "post_attention_norm.weight", "ssm_alpha.weight", "ssm_beta.weight",
                 "ssm_dt.bias", "ssm_a", "ssm_conv1d.weight", "ssm_norm.weight",
                 "attn_q_norm.weight", "attn_k_norm.weight", "ffn_gate_inp.weight",
                 "ffn_gate_inp_shexp.weight", "output_norm.weight")
    bad_f32 = [(t.name, t.type_name) for t in g.tensors
               if t.name.split(".", 2)[-1] in f32_tails
               and t.type_name not in ("F32", "BF16", "F16", "Q8_0", "IQ4_XS")]
    print(f"  плотные тензоры вне f32-пути: {len(bad_f32)}" +
          (f" -> {sorted({t for _, t in bad_f32})}, пример {bad_f32[0][0]}" if bad_f32 else " (всё принимается)"))
    bad = {b: r for b, r in ty.items()
           if r["gate_exps"] not in GU_TYPES or r["down_exps"] not in D_TYPES
           or r["gate_exps"] != r["up_exps"]}
    if not bad and not bad_f32:
        print(f"  Strata (сборка с Q6K_EXPERTS=ON): берёт все {len(ty)} слоёв")
        return
    if bad:
        first = min(bad)
        r = bad[first]
        print(f"  Strata: отказ на самом раннем слое blk.{first} (gate {r['gate_exps']} / down "
              f"{r['down_exps']}) — таких слоёв {len(bad)} из {len(ty)}; down в Q4_K в ядра не входит")
    if bad_f32:
        print(f"  Strata: плотные тензоры в недопустимом типе — движок остановится на {bad_f32[0][0]}")


if __name__ == "__main__":
    raise SystemExit(main())
