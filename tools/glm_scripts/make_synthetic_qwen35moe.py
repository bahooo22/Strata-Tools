"""Крошечная qwen35moe-модель для быстрых тестов загрузки/ядра, без 10-минутной загрузки.

    python make_synthetic_qwen35moe.py --out D:/Strata/Models/Test

Геометрия: 4 слоя (3 GDN + 1 attention), 4 эксперта (top-2), n_embd 256, n_ff 256,
head_dim 256, ssm_state 128, ssm_conv 4, vocab 248320 (словарь Qwen). Матрицы — Q4_K
или Q5_K, нормы/мелкие тензоры — F32. Веса нулевые (нормы 1), поэтому модель годится
для проверки загрузки, раскладки, KV и API, но не для качества.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

import numpy as np

ROOT = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti")
sys.path.insert(0, str(ROOT / "llama.cpp" / "gguf-py"))
from gguf import GGUFWriter, GGMLQuantizationType, quants  # noqa: E402

ARCH = "qwen35moe"
N_LAYER = 4
N_EMBD = 2048
N_HEAD = 16
N_HEAD_KV = 2
HEAD_DIM = 256
N_EXPERT = 256
TOP_K = 8
N_FF = 512
N_FF_SH = 512
SSM_STATE = 128
SSM_CONV = 4
SSM_K_HEADS = 16
SSM_V_HEADS = 32
SSM_INNER = SSM_STATE * SSM_V_HEADS
INTERVAL = 4
VOCAB = 248320


def qwen_tokens(pack: pathlib.Path) -> list[str]:
    vocab = pack / "vocab.json"
    if vocab.exists():
        data = json.loads(vocab.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            n = max(int(v) for v in data.values()) + 1
            out = [""] * max(n, VOCAB)
            for tok, idx in data.items():
                out[int(idx)] = tok
            return out[:VOCAB] if len(out) >= VOCAB else out + [""] * (VOCAB - len(out))
    return [f"t{i}" for i in range(VOCAB)]


def add_meta(w: GGUFWriter, tokens: list[str], name: str) -> None:
    w.add_string("general.name", name)
    w.add_uint32(f"{ARCH}.block_count", N_LAYER)
    w.add_uint32(f"{ARCH}.context_length", 262144)
    w.add_uint32(f"{ARCH}.embedding_length", N_EMBD)
    w.add_uint32(f"{ARCH}.attention.head_count", N_HEAD)
    w.add_uint32(f"{ARCH}.attention.head_count_kv", N_HEAD_KV)
    w.add_uint32(f"{ARCH}.attention.key_length", HEAD_DIM)
    w.add_uint32(f"{ARCH}.attention.value_length", HEAD_DIM)
    w.add_float32(f"{ARCH}.attention.layer_norm_rms_epsilon", 1e-6)
    w.add_float32(f"{ARCH}.rope.freq_base", 1e7)
    w.add_uint32(f"{ARCH}.rope.dimension_count", 64)
    w.add_uint32(f"{ARCH}.expert_count", N_EXPERT)
    w.add_uint32(f"{ARCH}.expert_used_count", TOP_K)
    w.add_uint32(f"{ARCH}.expert_feed_forward_length", N_FF)
    w.add_uint32(f"{ARCH}.expert_shared_feed_forward_length", N_FF_SH)
    w.add_uint32(f"{ARCH}.ssm.conv_kernel", SSM_CONV)
    w.add_uint32(f"{ARCH}.ssm.state_size", SSM_STATE)
    w.add_uint32(f"{ARCH}.ssm.group_count", SSM_K_HEADS)
    w.add_uint32(f"{ARCH}.ssm.time_step_rank", SSM_V_HEADS)
    w.add_uint32(f"{ARCH}.ssm.inner_size", SSM_INNER)
    w.add_uint32(f"{ARCH}.full_attention_interval", INTERVAL)
    w.add_uint32(f"{ARCH}.nextn_predict_layers", 0)
    w.add_tokenizer_model("gpt2")
    w.add_token_list(tokens)
    w.add_uint32("tokenizer.ggml.bos_token_id", 248044)
    w.add_uint32("tokenizer.ggml.eos_token_id", 248046)
    w.add_uint32("tokenizer.ggml.padding_token_id", 248044)


_expert_qtype: GGMLQuantizationType | None = None


def add_tensor(w: GGUFWriter, qtype: GGMLQuantizationType | None, name: str, shape: list[int],
               norm: bool = False) -> None:
    # GGUFWriter writes the numpy shape in reverse; the caller passes the GGUF order.
    np_shape = list(reversed(shape))
    arr = np.zeros(np_shape, dtype=np.float32)
    if norm or "norm.weight" in name:
        arr.fill(1.0)
    elif name.endswith("ssm_a"):
        arr.fill(-1.0)
    qt = _expert_qtype if _expert_qtype is not None and "_exps" in name else qtype
    if qt is not None and len(np_shape) >= 2 and np_shape[-1] % 32 == 0 and arr.size >= 65536:
        data = quants.quantize(arr, qt)
        w.add_tensor(name, data, raw_dtype=qt)
    else:
        w.add_tensor(name, arr)


def build(out: pathlib.Path, qtype: GGMLQuantizationType, tag: str,
          expert_qtype: GGMLQuantizationType | None) -> pathlib.Path:
    global _expert_qtype
    _expert_qtype = expert_qtype
    path = out / f"synthetic-qwen35moe-{tag}.gguf"
    w = GGUFWriter(str(path), ARCH)
    add_meta(w, qwen_tokens(pathlib.Path(r"D:\Strata\packs\qwen36-iq4xs\tokenizer")), path.stem)
    conv_channels = 2 * SSM_STATE * SSM_K_HEADS + SSM_INNER
    add_tensor(w, qtype, "token_embd.weight", [N_EMBD, VOCAB])
    add_tensor(w, qtype, "output.weight", [N_EMBD, VOCAB])
    add_tensor(w, None, "output_norm.weight", [N_EMBD], norm=True)
    for l in range(N_LAYER):
        p = f"blk.{l}."
        add_tensor(w, None, p + "ffn_gate_inp.weight", [N_EMBD, N_EXPERT])
        add_tensor(w, None, p + "ffn_gate_inp_shexp.weight", [N_EMBD], norm=True)
        add_tensor(w, qtype, p + "ffn_gate_shexp.weight", [N_EMBD, N_FF_SH])
        add_tensor(w, qtype, p + "ffn_up_shexp.weight", [N_EMBD, N_FF_SH])
        add_tensor(w, qtype, p + "ffn_down_shexp.weight", [N_FF_SH, N_EMBD])
        add_tensor(w, qtype, p + "ffn_gate_exps.weight", [N_EMBD, N_FF, N_EXPERT])
        add_tensor(w, qtype, p + "ffn_up_exps.weight", [N_EMBD, N_FF, N_EXPERT])
        add_tensor(w, qtype, p + "ffn_down_exps.weight", [N_FF, N_EMBD, N_EXPERT])
        add_tensor(w, None, p + "attn_norm.weight", [N_EMBD], norm=True)
        add_tensor(w, None, p + "post_attention_norm.weight", [N_EMBD], norm=True)
        if (l + 1) % INTERVAL == 0:
            add_tensor(w, qtype, p + "attn_q.weight", [N_EMBD, 2 * N_HEAD * HEAD_DIM])
            add_tensor(w, qtype, p + "attn_k.weight", [N_EMBD, N_HEAD_KV * HEAD_DIM])
            add_tensor(w, qtype, p + "attn_v.weight", [N_EMBD, N_HEAD_KV * HEAD_DIM])
            add_tensor(w, qtype, p + "attn_output.weight", [N_HEAD * HEAD_DIM, N_EMBD])
            add_tensor(w, None, p + "attn_q_norm.weight", [HEAD_DIM], norm=True)
            add_tensor(w, None, p + "attn_k_norm.weight", [HEAD_DIM], norm=True)
        else:
            add_tensor(w, qtype, p + "attn_qkv.weight", [N_EMBD, conv_channels])
            add_tensor(w, qtype, p + "attn_gate.weight", [N_EMBD, SSM_INNER])
            add_tensor(w, qtype, p + "ssm_out.weight", [SSM_INNER, N_EMBD])
            add_tensor(w, None, p + "ssm_conv1d.weight", [SSM_CONV, conv_channels])
            add_tensor(w, None, p + "ssm_alpha.weight", [N_EMBD, SSM_V_HEADS])
            add_tensor(w, None, p + "ssm_beta.weight", [N_EMBD, SSM_V_HEADS])
            add_tensor(w, None, p + "ssm_a", [SSM_V_HEADS])
            add_tensor(w, None, p + "ssm_dt.bias", [SSM_V_HEADS])
            add_tensor(w, None, p + "ssm_norm.weight", [SSM_STATE], norm=True)
    t0 = time.time()
    w.write_header_to_file()
    w.write_kv_data_to_file()
    w.write_tensors_to_file()
    w.close()
    print(f"{path}: {path.stat().st_size / 1048576:.1f} MiB, {time.time() - t0:.1f}s")
    return path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=r"D:\Strata\Models\Test")
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    build(out, GGMLQuantizationType.Q4_0, "q4_0", GGMLQuantizationType.Q4_0)
    build(out, GGMLQuantizationType.Q5_1, "q5_1", GGMLQuantizationType.Q8_0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
