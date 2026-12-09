#!/usr/bin/env python
"""gguf_types_scan_2026-11-20.py - the ggml types of the tensors the Qwen3.6 driver checks, per model.

Reads only the GGUF header (no weights): name, type and dims of ssm_alpha/ssm_beta, the routed experts,
token_embd, output and the shared expert. Prints one line per tensor: name type type_name dims.
"""
import struct
import sys

TYPES = {0: "F32", 1: "F16", 2: "Q4_0", 3: "Q4_1", 6: "Q5_0", 7: "Q5_1", 8: "Q8_0", 10: "Q2_K", 11: "Q3_K",
         12: "Q4_K", 13: "Q5_K", 14: "Q6_K", 16: "IQ2_XXS", 17: "IQ2_XS", 18: "IQ3_XXS", 20: "IQ4_NL",
         21: "IQ3_S", 22: "IQ2_S", 23: "IQ4_XS", 29: "IQ1_S", 30: "BF16", 40: "NVFP4"}
WANT = ("ssm_alpha", "ssm_beta", "ffn_gate_exps", "ffn_down_exps", "token_embd", "output",
        "ffn_gate_shexp", "ffn_gate_inp")
SCALAR = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 8: 8, 9: 8, 10: 8, 11: 8, 12: 8}
FMT = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}


def read_str(f):
    n = struct.unpack("<Q", f.read(8))[0]
    return f.read(n).decode("utf-8", "replace")


def skip(f, t):
    if t == 8:
        read_str(f); return
    if t == 9:
        et = struct.unpack("<I", f.read(4))[0]
        n = struct.unpack("<Q", f.read(8))[0]
        for _ in range(n):
            skip(f, et)
        return
    f.read(SCALAR[t])


def main() -> int:
    for path in sys.argv[1:]:
        print(f"== {path}")
        with open(path, "rb") as f:
            if f.read(4) != b"GGUF":
                print("  not a GGUF"); continue
            ver = struct.unpack("<I", f.read(4))[0]
            nt = struct.unpack("<Q", f.read(8))[0]
            nkv = struct.unpack("<Q", f.read(8))[0]
            for _ in range(nkv):
                read_str(f)
                t = struct.unpack("<I", f.read(4))[0]
                skip(f, t)
            found = {}
            for _ in range(nt):
                name = read_str(f)
                nd = struct.unpack("<I", f.read(4))[0]
                dims = struct.unpack("<" + "Q" * nd, f.read(8 * nd))
                t = struct.unpack("<I", f.read(4))[0]
                f.read(8)   # offset
                if any(w in name for w in WANT) and "blk.0." in name or name in ("token_embd.weight", "output.weight"):
                    found[name] = (t, dims)
            for name in sorted(found):
                t, dims = found[name]
                print(f"  {name:34s} {TYPES.get(t, t)!s:8s} dims={list(dims)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
