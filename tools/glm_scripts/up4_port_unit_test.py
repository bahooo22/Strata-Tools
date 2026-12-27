#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Port the upstream nc_unit_test.cpp additions (464a7bde8: hold/random-seed/tmax-clamp/iq1s tests)
into our split tests (tests/unit_test_split_serve.cuh has main; includes live in unit_test_core.cuh)."""
import pathlib
import subprocess
import sys

root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
N = "\n"


def sub1(t, old, new, label):
    assert t.count(old) == 1, (label, t.count(old), old[:70])
    return t.replace(old, new)


up = subprocess.run(["git", "-C", str(root), "show", "upstream/main:engine/src/nemochonk/nc_unit_test.cpp"],
                    capture_output=True, check=True).stdout.decode("utf-8")
a = up.index("static bool test_serve_hold_bounds() {")
b = up.index("\nint main() {", a)
block = up[a:b].rstrip("\n") + "\n\n"

p = root / "engine/src/nemochonk/tests/unit_test_split_serve.cuh"
t = p.read_text(encoding="utf-8")
assert t.count("int main(int argc,char** argv) {") == 1
t = t.replace("int main(int argc,char** argv) {", block + "int main(int argc,char** argv) {")
t = sub1(t, "    ok &= test_peer_direct_signal_mxfp4();\n",
         N.join(["    ok &= test_peer_direct_signal_mxfp4();",
                 "    ok &= test_serve_hold_bounds();",
                 "    ok &= test_random_default_seed();",
                 "    ok &= test_ncx_tmax_clamp_11238();",
                 "    ok &= test_iq1s_codec_parity();", ""]), "main calls")
p.write_text(t, encoding="utf-8", newline="\n")
print("unit_test_split_serve.cuh patched")

p = root / "engine/src/nemochonk/tests/unit_test_core.cuh"
t = p.read_text(encoding="utf-8")
t = sub1(t, '#include "ncx/ncx_gdp_halo_plan.hpp"\n',
         '#include "ncx/ncx_gdp_halo_plan.hpp"\n#include "ncx/ncx_iq_codec.cuh"\n#include "ncx/ncx_prefill_clamp.hpp"\n', "includes")
p.write_text(t, encoding="utf-8", newline="\n")
print("unit_test_core.cuh patched")
