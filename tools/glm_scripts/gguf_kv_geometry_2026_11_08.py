"""Геометрия KV-кэша heretic Q4_K_M по метаданным GGUF: байт на токен и аллокация по окнам.

    python gguf_kv_geometry_2026_11_08.py [--gguf <путь>]

Нужно, чтобы перевести вопрос этапа J «падает ли pp от размера окна или от размера аллокации»
в арифметику: если у точек разная аллоцированная память KV при одном и том же промпте, гипотеза
«порог аллокации» проверяема на существующих числах, а прогноз опирается на расчёт, а не на догадку.

Журналы серии (E:/tmp/llama-heretic-q4km-*-p1.log) печатают только slot-строки: при verbosity 3
(llama-kv-cache.cpp:280 пишет KV buffer size уровнем INFO) строк о памяти в них нет. Поэтому
геометрия берётся из заголовка GGUF, а фактическую аллокацию обязан снять прогон с -lv 4.

Читается только блок ключей: GGUF идёт «магическая строка, версия, число тензоров, число ключей,
ключи», а массив токенизатора занимает единицы МиБ, поэтому парсер потоковый и останавливается
на последнем ключе — весь файл (19.78 ГиБ) не читается.

--selftest: битый magic обязан дать rc=1, заголовок эталонного файла — распознаться.
"""
from __future__ import annotations

import argparse
import pathlib
import struct
import sys

TYPES = ("u8", "i8", "u16", "i16", "u32", "i32", "f32", "bool", "string", "array", "u64", "i64", "f64")
SCALAR = {"u8": ("<B", 1), "i8": ("<b", 1), "u16": ("<H", 2), "i16": ("<h", 2),
          "u32": ("<I", 4), "i32": ("<i", 4), "f32": ("<f", 4), "u64": ("<Q", 8),
          "i64": ("<q", 8), "f64": ("<d", 8)}
DEFAULT_GGUF = r"D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf"
WINDOWS = [65536, 81920, 98304, 110592, 122880, 131072, 163840]
# Байт на один элемент KV: q4_0 = 18 байта на блок из 32 значений (scale/мин fp16 + d),
# то есть 0.5625; q8_0 = 34/32 = 1.0625.
KV_BYTES = {"f32": 4.0, "f16": 2.0, "bf16": 2.0, "q8_0": 1.0625, "q4_0": 0.5625}
HEAD_LIMIT = 512 << 20  # стоп-лимит: дальше уже не заголовок, а данные тензоров


class Reader:
    def __init__(self, fh):
        self.fh = fh
        self.pos = 0

    def need(self, n: int) -> bytes:
        if self.pos + n > HEAD_LIMIT:
            raise ValueError("ключевая область превысила %d МиБ — это не заголовок" % (HEAD_LIMIT >> 20))
        b = self.fh.read(n)
        if len(b) != n:
            raise ValueError("неожиданный конец файла на смещении %d" % self.pos)
        self.pos += n
        return b

    def u32(self) -> int:
        return struct.unpack("<I", self.need(4))[0]

    def u64(self) -> int:
        return struct.unpack("<Q", self.need(8))[0]

    def scalar(self, name: str):
        fmt, sz = SCALAR[name]
        return struct.unpack(fmt, self.need(sz))[0]

    def string(self) -> str:
        n = self.u64()
        if n > (64 << 20):
            raise ValueError("неправдомерная длина строки %d" % n)
        return self.need(n).decode("utf-8", "replace")

    def value(self, t: int):
        name = TYPES[t]
        if name == "string":
            return self.string()
        if name == "bool":
            return self.need(1)[0] != 0
        if name != "array":
            return self.scalar(name)
        et = self.u32()
        cnt = self.u64()
        en = TYPES[et]
        out = []
        for _ in range(cnt):
            if en == "string":
                out.append(self.string())
            elif en == "bool":
                out.append(self.need(1)[0] != 0)
            elif en == "array":
                raise ValueError("вложенные массивы в метаданных GGUF не ожидались")
            else:
                out.append(self.scalar(en))
        return out


def parse(path: pathlib.Path):
    with path.open("rb") as fh:
        r = Reader(fh)
        magic = r.need(4)
        if magic != b"GGUF":
            raise ValueError("не GGUF (magic %r)" % magic)
        ver = r.u32()
        n_tensors = r.u64()
        n_kv = r.u64()
        kv = {}
        for _ in range(n_kv):
            key = r.string()
            t = r.u32()
            kv[key] = r.value(t)
    return ver, n_tensors, kv


def g(kv, *names):
    for n in names:
        if n in kv:
            return kv[n]
    return None


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--gguf", default=DEFAULT_GGUF)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        p = pathlib.Path(a.gguf)
        try:
            ver, nt, kv = parse(p)
        except Exception as exc:  # noqa: BLE001
            print("[FAIL] эталонный заголовок не разобрался: %s" % exc)
            return 1
        ok1 = nt > 0 and g(kv, "general.architecture") is not None
        tmp = pathlib.Path(r"E:\tmp\gguf_kv_selftest.bin")
        tmp.write_bytes(b"XXXX" + p.open("rb").read(64)[4:])
        caught = False
        try:
            parse(tmp)
        except ValueError:
            caught = True
        tmp.unlink(missing_ok=True)
        print("саботаж-контроль: эталон распакован (tensors %d, ключей %d, версия %d), "
              "битый magic пойман = %s" % (nt, len(kv), ver, caught))
        return 0 if (ok1 and caught) else 1

    p = pathlib.Path(a.gguf)
    if not p.exists():
        print("[FAIL] нет файла %s — геометрию взять неоткуда" % p)
        return 1
    ver, n_tensors, kv = parse(p)
    print("файл: %s (полный размер %.2f ГиБ)" % (p.name, p.stat().st_size / 2**30))
    print("GGUF версии %d, тензоров %d, ключей %d" % (ver, n_tensors, len(kv)))
    arch = g(kv, "general.architecture")
    n_layer = g(kv, "%s.block_count" % arch)
    n_head = g(kv, "%s.attention.head_count" % arch)
    n_kv_head = g(kv, "%s.attention.head_count_kv" % arch)
    embd = g(kv, "%s.embedding_length" % arch)
    head_dim = g(kv, "%s.attention.key_length" % arch) or (embd // n_head if n_head else None)
    interval = g(kv, "%s.full_attention_interval" % arch)
    print("архитектура %s, слоёв %s, голов %s, KV-голов %s, head_dim %s, embedding %s, "
          "full_attention_interval %s" % (arch, n_layer, n_head, n_kv_head, head_dim, embd, interval))
    for k in sorted(kv):
        if any(s in k for s in ("interval", "swa", "linear", "ssm", "context_length",
                                "attention.", "block_count", "head_count")):
            v = kv[k]
            if isinstance(v, list):
                v = "array[%d] %s..%s" % (len(v), v[0] if v else "-", v[-1] if v else "-")
            print("  %s = %s" % (k, v))

    n_full = n_layer
    if interval and n_layer:
        n_full = -(-n_layer // interval)  # ceil: каждый interval-й слой — full attention
    if not (n_full and n_kv_head and head_dim):
        print("[FAIL] не хватает полей (block_count / head_count_kv / key_length) для расчёта KV")
        return 1
    per_token = {qn: 2 * n_full * n_kv_head * head_dim * qb for qn, qb in KV_BYTES.items()}
    print("слоёв, держящих KV: %s из %s (интервал %s)" % (n_full, n_layer, interval))
    print("байт на токен (K и V вместе): " + ", ".join(
          "%s = %.1f КиБ" % (qn, per_token[qn] / 1024) for qn in ("f32", "f16", "q8_0", "q4_0")))
    print("окно, аллокация KV (МиБ) при f32 / f16 / q8_0 / q4_0:")
    for w in WINDOWS:
        print("  %7d: %s" % (w, " / ".join("%.0f" % (per_token[q] * w / 2**20)
                                           for q in ("f32", "f16", "q8_0", "q4_0"))))
    print("сколько токенов KV умещается в 512 / 1024 / 2048 МиБ:")
    for mib in (512, 1024, 2048):
        print("  %5d МиБ: %s" % (mib, ", ".join("%s = %.0f ток." % (qn, mib * 2**20 / per_token[qn])
                                                for qn in ("f32", "f16", "q8_0", "q4_0"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
