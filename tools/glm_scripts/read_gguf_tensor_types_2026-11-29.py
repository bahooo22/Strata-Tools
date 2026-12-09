from __future__ import annotations

import argparse
import struct
from pathlib import Path


TYPES = {
    0: "F32", 1: "F16", 2: "Q4_0", 3: "Q4_1", 6: "Q5_0", 7: "Q5_1",
    8: "Q8_0", 9: "Q8_1", 10: "Q2_K", 11: "Q3_K", 12: "Q4_K", 13: "Q5_K",
    14: "Q6_K", 15: "Q8_K", 16: "IQ2_XXS", 17: "IQ2_XS", 18: "IQ3_XXS",
    19: "IQ1_S", 20: "IQ4_NL", 21: "IQ3_S", 22: "IQ2_S", 23: "IQ4_XS", 24: "IQ1_M",
}
FIXED = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}


def read_value(fh, value_type: int) -> None:
    if value_type in FIXED:
        fh.read(struct.calcsize(FIXED[value_type]))
        return
    if value_type == 8:
        size = struct.unpack("<Q", fh.read(8))[0]
        fh.read(size)
        return
    if value_type == 9:
        element_type = struct.unpack("<I", fh.read(4))[0]
        count = struct.unpack("<Q", fh.read(8))[0]
        for _ in range(count):
            read_value(fh, element_type)
        return
    raise ValueError(f"unsupported GGUF value type: {value_type}")


def read_string(fh) -> str:
    size = struct.unpack("<Q", fh.read(8))[0]
    return fh.read(size).decode("utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    parser.add_argument("--contains", default="ffn_")
    parser.add_argument("--limit", type=int, default=24)
    args = parser.parse_args()
    with args.file.open("rb") as fh:
        if fh.read(4) != b"GGUF":
            raise ValueError("not a GGUF file")
        version = struct.unpack("<I", fh.read(4))[0]
        if version != 3:
            raise ValueError(f"unsupported GGUF version: {version}")
        tensor_count = struct.unpack("<Q", fh.read(8))[0]
        metadata_count = struct.unpack("<Q", fh.read(8))[0]
        for _ in range(metadata_count):
            read_string(fh)
            value_type = struct.unpack("<I", fh.read(4))[0]
            read_value(fh, value_type)
        shown = 0
        counts: dict[str, int] = {}
        for _ in range(tensor_count):
            name = read_string(fh)
            dimensions = struct.unpack("<I", fh.read(4))[0]
            fh.read(dimensions * 8)
            tensor_type = struct.unpack("<I", fh.read(4))[0]
            fh.read(8)
            if args.contains in name:
                label = TYPES.get(tensor_type, str(tensor_type))
                counts[label] = counts.get(label, 0) + 1
                if shown < args.limit:
                    print(f"{name}\t{label}\t{tensor_type}")
                    shown += 1
        print("counts\t" + ",".join(f"{name}={count}" for name, count in sorted(counts.items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
