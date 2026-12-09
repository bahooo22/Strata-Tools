# GGUF-зонд: снять метаданные модели, чтобы статически ответить, вошла ли 8-lane ветка STRATA_DOWN_SUB8
# и какая ширина у экспертов. Только чтение заголовка файла (первые несколько MiB), в модель ничего не пишется.
# Якоря предикатов: iq_kernels.cu:7003 (lds_down_ok), :6128 (use_sub8), :6122-6123 (nb/n_items),
# Fmt<20> qk=32/ipb=2 (iq_kernels.cu:807), Fmt<42> (:817), Fmt<40> (:903).
import struct
import sys

DEFAULT = r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT

TYPE_NAME = {3: "Q4_0", 6: "Q5_1", 7: "Q8_0", 8: "Q8_1", 10: "Q2_K", 12: "Q4_K", 13: "Q5_K", 14: "Q6_K",
             20: "IQ4_NL", 21: "IQ3_S", 22: "IQ2_S", 23: "IQ4_XS", 29: "IQ1_M", 40: "NVFP4", 42: "Q2_0"}
KV_TYPE_NAMES = {0: "u8", 1: "i8", 2: "u16", 3: "i16", 4: "u32", 5: "i32", 6: "f32", 7: "bool",
                 8: "string", 9: "array", 10: "u64", 11: "i64", 12: "f64"}


class Cursor:
    def __init__(self, fh):
        self.fh = fh
        self.buf = bytearray()
        self.pos = 0      # absolute offset of buf[0]
        self.cur = 0      # absolute read cursor

    def need(self, n):
        while self.cur + n > self.pos + len(self.buf):
            chunk = self.fh.read(max(n, 1 << 20))
            if not chunk:
                raise EOFError("short read at %d" % (self.cur + n))
            self.buf.extend(chunk)
        off = self.cur - self.pos
        self.cur += n
        return bytes(self.buf[off:off + n])

    def u32(self):
        return struct.unpack("<I", self.need(4))[0]

    def u64(self):
        return struct.unpack("<Q", self.need(8))[0]

    def string(self):
        n = self.u64()
        return self.need(n).decode("utf-8", "replace")


def read_value(c, t):
    if t == 0:
        return c.need(1)[0]
    if t == 1:
        return struct.unpack("<b", c.need(1))[0]
    if t == 2:
        return struct.unpack("<H", c.need(2))[0]
    if t == 3:
        return struct.unpack("<h", c.need(2))[0]
    if t == 4:
        return c.u32()
    if t == 5:
        return struct.unpack("<i", c.need(4))[0]
    if t == 6:
        return struct.unpack("<f", c.need(4))[0]
    if t == 7:
        return c.need(1)[0] != 0
    if t == 8:
        return c.string()
    if t == 10:
        return c.u64()
    if t == 11:
        return struct.unpack("<q", c.need(8))[0]
    if t == 12:
        return struct.unpack("<d", c.need(8))[0]
    if t == 9:
        et = c.u32()
        n = c.u64()
        return [read_value(c, et) for _ in range(n)]
    raise ValueError("unknown kv type %d" % t)


INTEREST = ("n_ff", "n_head", "n_expert", "n_ffn", "block_count", "ftype", "rope", "vocab",
            "expert_used", "name", "architecture", "quant",
            "attn", "head", "dim", "ctx", "layer", "ssm", "gated", "hidden")

with open(path, "rb") as fh:
    c = Cursor(fh)
    magic = c.need(4)
    if magic != b"GGUF":
        sys.exit("не GGUF: %r" % (magic,))
    version = c.u32()
    n_tensors = c.u64()
    n_kv = c.u64()
    print("версия %d, тензоров %d, KV %d" % (version, n_tensors, n_kv))
    arch = None
    meta = {}
    for _ in range(n_kv):
        k = c.string()
        t = c.u32()
        v = read_value(c, t)
        meta[k] = v
        if any(s in k for s in INTEREST):
            shown = v
            if isinstance(v, list) and len(v) > 12:
                shown = "%d значений, первые: %r" % (len(v), v[:12])
            print("  %-46s %-6s %s" % (k, KV_TYPE_NAMES[t], shown))
        if k.endswith(".architecture"):
            arch = v
    # массив описаний тензоров идёт сразу за KV (выравнивание нужно только перед data-сегментом)
    expert_rows = {}
    for i in range(n_tensors):
        name = c.string()
        if len(name) > 512:
            sys.exit("распарсился: имя тензора длиной %d на объекте %d" % (len(name), i))
        nd = c.u32()
        if nd > 8:
            sys.exit("распарсился: n_dims=%d на объекте %d" % (nd, i))
        dims = [c.u64() for _ in range(nd)]
        dt = c.u32()
        c.u64()  # offset
        if i < 3 or "blk.0." in name and ("ffn" in name or "attn" in name):
            print("  [%d] %-42s dims=%s type=%s" % (i, name, dims, TYPE_NAME.get(dt, dt)))
        if "ffn_down_exps" in name:
            expert_rows.setdefault(("down", dt, tuple(dims)), 0)
            expert_rows[("down", dt, tuple(dims))] += 1
        if "ffn_gate_exps" in name:
            expert_rows.setdefault(("gate", dt, tuple(dims)), 0)
            expert_rows[("gate", dt, tuple(dims))] += 1
        if "ffn_up_exps" in name:
            expert_rows.setdefault(("up", dt, tuple(dims)), 0)
            expert_rows[("up", dt, tuple(dims))] += 1

print("\n=== типы экспертных тензоров (роль, тип, dims -> число слоёв) ===")
for key in sorted(expert_rows):
    print("  %s" % (key,))

down_types = sorted({k[1] for k in expert_rows if k[0] == "down"})
down_dims = sorted({k[2] for k in expert_rows if k[0] == "down"})
print("\n=== verdict по коду ===")
# ширина эксперта берётся из dims тензора: down = [n_ff, n_expert, ...] (первая ось — K путь down)
for dt in down_types:
    name = TYPE_NAME.get(dt, "id %d" % dt)
    print("  down type %s (%d): native_down_lds_kernel достижим = %s  [iq_kernels.cu:7003]"
          % (name, dt, dt in (20, 40, 42)))
    qk = 32 if dt == 20 else 64 if dt in (40, 42) else None
    if qk is None:
        continue
    for dims in down_dims:
        n_ff = dims[0]
        nb = n_ff // qk
        n_items = nb * 2
        print("    dims=%s ; n_ff=%d ; nb = n_ff/qk = %d ; n_items = nb*ipb = %d ; "
              "предикат use_sub8 (40|20) = %s" % (list(dims), n_ff, nb, n_items, n_items in (40, 20)))
