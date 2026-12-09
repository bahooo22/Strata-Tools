"""Собирает kv-alias.patch: алиасы --kv / --cache-type-k|v для разбора аргументов q36.

    python build_kv_alias_patch.py

Читает копию файла на ревизии 27101229 (E:/tmp/kv-alias-base/q36_engine.cu), делает три правки,
пишет unified diff в 2026-11-05_session/pr-fixes/kv-alias.patch и проверочную копию в
E:/tmp/kv-alias-check/src/qwen35/q36_engine.cu (дерево проекта не трогает).
"""
from __future__ import annotations

import difflib
import os

BASE = "E:/tmp/kv-alias-base/q36_engine.cu"
CHECK = "E:/tmp/kv-alias-check/src/qwen35/q36_engine.cu"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "2026-11-05_session", "pr-fixes", "kv-alias.patch")
PATH = "src/qwen35/q36_engine.cu"

OLD_DECL = """    int kv_type = KV_F32;
    for (int i = 1; i < argc; ++i) {
"""

NEW_DECL = """    int kv_type = KV_F32;
    std::string ck, cv;   // --cache-type-k / --cache-type-v, kept aside: they only make sense as a pair
    // strata's KV names on this engine's formats: int8 is our q8_0 (a 34 B block of 32 values), and there is no
    // fp16 cache here, so f16 lands on fp32
    auto kv_of = [](const std::string& v) -> int {
        if (v == "q8_0" || v == "q8" || v == "int8") return KV_Q8;
        if (v == "q5_1" || v == "q51") return KV_Q51;
        if (v == "q5_0" || v == "q5") return KV_Q5;
        if (v == "q4_0" || v == "q4") return KV_Q4;
        if (v == "fp32" || v == "f32" || v == "fp16" || v == "f16") return KV_F32;
        return -1;
    };
    for (int i = 1; i < argc; ++i) {
"""

OLD_KV = """        else if (a == "--kv-type") {
            const std::string v = next();
            if (v == "q8_0" || v == "q8") kv_type = KV_Q8;
            else if (v == "q5_1" || v == "q51") kv_type = KV_Q51;
            else if (v == "q5_0" || v == "q5") kv_type = KV_Q5;
            else if (v == "q4_0" || v == "q4") kv_type = KV_Q4;
            else if (v == "fp32" || v == "f32") kv_type = KV_F32;
            else { std::fprintf(stderr, "strata-q36: --kv-type takes fp32, q8_0, q5_1, q5_0 or q4_0\\n"); return 2; }
        }
"""

NEW_KV = """        else if (a == "--kv-type" || a == "--kv") {
            const std::string v = next();
            if (v == "k8v4") {   // Flash-Next's pair (INT8 K over a rotated Q4_0 V): this engine keeps one format
                std::fprintf(stderr, "strata-q36: --kv k8v4 wants a format per cache and q36 stores K and V in one "
                                     "-- take q4_0 or q8_0\\n");
                return 2;
            }
            if ((kv_type = kv_of(v)) < 0) {
                std::fprintf(stderr, "strata-q36: --kv-type takes fp32, q8_0, q5_1, q5_0 or q4_0\\n");
                return 2;
            }
            if (v == "fp16" || v == "f16")
                std::fprintf(stderr, "strata-q36: --kv %s: this engine has no fp16 cache, keeping it in fp32\\n",
                             v.c_str());
        }
        else if (a == "--cache-type-k") ck = next();
        else if (a == "--cache-type-v") cv = next();
"""

OLD_TAIL = """    if (chunk < 0 || chunk > 4096 || ctx < 256) { std::fprintf(stderr, "strata-q36: bad --chunk / --max-context\\n"); return 2; }
"""

NEW_TAIL = OLD_TAIL + """    if (ck.empty() != cv.empty())
        { std::fprintf(stderr, "strata-q36: --cache-type-k and --cache-type-v only work as a pair\\n"); return 2; }
    if (!ck.empty()) {
        if (ck != cv) { std::fprintf(stderr, "strata-q36: q36 keeps one format for K and V: --cache-type-k %s and "
                                             "--cache-type-v %s cannot mix\\n", ck.c_str(), cv.c_str()); return 2; }
        if ((kv_type = kv_of(ck)) < 0)
            { std::fprintf(stderr, "strata-q36: --cache-type takes fp32, q8_0, q5_1, q5_0 or q4_0\\n"); return 2; }
    }
"""


def main() -> int:
    src = open(BASE, encoding="utf-8", newline="").read()
    dst = src
    for old, new in ((OLD_DECL, NEW_DECL), (OLD_KV, NEW_KV), (OLD_TAIL, NEW_TAIL)):
        n = dst.count(old)
        if n != 1:
            raise SystemExit("якорь встречается %d раз(а), правку не собираю: %r" % (n, old[:60]))
        dst = dst.replace(old, new)
    diff = list(difflib.unified_diff(src.split("\n"), dst.split("\n"),
                                     fromfile="a/" + PATH, tofile="b/" + PATH, lineterm=""))
    if not diff:
        raise SystemExit("пустой diff")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(diff) + "\n")
    os.makedirs(os.path.dirname(CHECK), exist_ok=True)
    with open(CHECK, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(dst)
    print("patch ->", OUT)
    print("hunks:", sum(1 for l in diff if l.startswith("@@")),
          "+", sum(1 for l in diff if l.startswith("+") and not l.startswith("+++")),
          "-", sum(1 for l in diff if l.startswith("-") and not l.startswith("---")),
          "| longest new line:", max((len(l) - 1 for l in diff if l.startswith("+")), default=0))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
