#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Короткий дамп метаданных GGUF (только заголовок KV, веса не читаются).

usage: python nem_gguf_meta.py <gguf> [подстрока1 подстрока2 ...]

Без подс строк печатает всё, кроме длинных массивов (токениizer-словари сворачиваются).
"""
import struct
import sys

SZ = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
TY = {0: "u8", 1: "i8", 2: "u16", 3: "i16", 4: "u32", 5: "i32", 6: "f32", 7: "bool",
      8: "str", 9: "arr", 10: "u64", 11: "i64", 12: "f64"}


def main():
    path = sys.argv[1]
    pats = [p.lower() for p in sys.argv[2:]]
    with open(path, "rb") as f:
        assert f.read(4) == b"GGUF", "not a GGUF"
        ver = struct.unpack("<I", f.read(4))[0]
        n_tensors = struct.unpack("<Q", f.read(8))[0]
        n_kv = struct.unpack("<Q", f.read(8))[0]
        print("version=%d n_tensors=%d n_kv=%d" % (ver, n_tensors, n_kv))

        def rstr():
            return f.read(struct.unpack("<Q", f.read(8))[0]).decode("utf-8", "replace")

        def val(t):
            if t == 0 or t == 7:
                return f.read(1)[0]
            if t == 2:
                return struct.unpack("<H", f.read(2))[0]
            if t == 3:
                return struct.unpack("<h", f.read(2))[0]
            if t == 4:
                return struct.unpack("<I", f.read(4))[0]
            if t == 5:
                return struct.unpack("<i", f.read(4))[0]
            if t == 6:
                return struct.unpack("<f", f.read(4))[0]
            if t == 10:
                return struct.unpack("<Q", f.read(8))[0]
            if t == 11:
                return struct.unpack("<q", f.read(8))[0]
            if t == 12:
                return struct.unpack("<d", f.read(8))[0]
            if t == 8:
                return rstr()
            at = struct.unpack("<I", f.read(4))[0]
            n = struct.unpack("<Q", f.read(8))[0]
            esz = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}.get(at)
            if n > 32 and esz:
                f.read(esz * n)
                return "<%d x %s: %d B skipped>" % (n, TY[at], esz * n)
            if n > 32:
                head = [val(at) for _ in range(4)]
                for _ in range(n - 4):
                    val(at)
                return "<%d x %s: %r ...>" % (n, TY[at], head)
            return [val(at) for _ in range(n)]

        for _ in range(n_kv):
            k = rstr()
            t = struct.unpack("<I", f.read(4))[0]
            v = val(t)
            if not pats or any(p in k.lower() for p in pats):
                s = repr(v)
                print("%-52s %-4s %s" % (k, TY[t], s if len(s) < 400 else s[:400] + " ..."))


if __name__ == "__main__":
    main()
