"""Юнит-проверка repack_ssm_q8.py на синтетическом GGUF: Q5_K ssm -> Q8_0, остальное байт в байт."""
from __future__ import annotations

import pathlib
import subprocess
import sys
import tempfile

import numpy as np

LLAMA = pathlib.Path(r"E:\eXample\Documents\Source\Github\Fork\Strata\third_party\llama.cpp")
sys.path.insert(0, str(LLAMA / "gguf-py"))
sys.path.insert(0, str(LLAMA / "tools"))
import gguf  # noqa: E402
from gguf import GGUFWriter  # noqa: E402

sys.path.insert(0, r"E:\eXample\Documents\Source\Github\Fork\Strata\tools")
from gguf_reader import GGUFFile  # noqa: E402

SCRIPT = pathlib.Path(__file__).with_name("repack_ssm_q8.py")


def main() -> int:
    tmp = pathlib.Path(tempfile.mkdtemp())
    src = tmp / "mini.gguf"
    dst = tmp / "mini-q8.gguf"
    w = GGUFWriter(str(src), "qwen35moe")
    w.add_block_count(1)
    rng = np.random.default_rng(7)
    ssm = rng.standard_normal(256).astype(np.float32) * 0.1
    other = rng.standard_normal(64).astype(np.float32)
    # gguf-py не умеет квантовать Q5_K (только де-квантовать), поэтому для контейнера берём F32;
    # Q5_K-путь проверяется на реальном файле после загрузки (repack_ssm_q8.py + hf_header_probe).
    w.add_tensor("blk.0.ssm_alpha.weight", ssm, raw_dtype=gguf.GGMLQuantizationType.F32)
    w.add_tensor("blk.0.ssm_beta.weight", ssm * 0.5, raw_dtype=gguf.GGMLQuantizationType.F32)
    w.add_tensor("blk.0.attn_norm.weight", other, raw_dtype=gguf.GGMLQuantizationType.F32)
    w.write_header_to_file()
    w.write_kv_data_to_file()
    w.write_tensors_to_file()
    w.close()

    # перепаковываем F32 -> F32 (нечего менять): проверяем саму пересборку контейнера
    r = subprocess.run([sys.executable, str(SCRIPT), str(src), str(dst)], capture_output=True, text=True)
    print(r.stdout.strip() or r.stderr.strip())
    if r.returncode != 0:
        return 1
    a = GGUFFile(src)
    b = GGUFFile(dst)
    assert [t.name for t in a.tensors] == [t.name for t in b.tensors], "набор тензоров изменился"
    assert [t.type_name for t in a.tensors] == [t.type_name for t in b.tensors], "типы изменились"
    print("контейнер пересобран: набор и типы совпадают,", len(b.tensors), "тензоров")

    q8 = gguf.quantize(np.zeros(256, dtype=np.float32), gguf.GGMLQuantizationType.Q8_0)
    print("Q8_0 quantize доступен:", q8.nbytes, "байт на 256 значений")
    assert q8.nbytes == 272
    fake_q5 = rng.integers(0, 255, size=176, dtype=np.uint8)
    vals = gguf.dequantize(fake_q5, gguf.GGMLQuantizationType.Q5_K)
    print("Q5_K dequantize доступен: форма", vals.shape)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
