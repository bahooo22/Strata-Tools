import io
p = "C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine/src/nemotron/nemotron_gpu.cu"
s = io.open(p, encoding="utf-8").read()
old1 = '"quantize_cols: n_in=%d nj=%d j=%d n=%d: %s\n", n_in, nj, j, n, e.what());'
new1 = '"quantize_cols: n_in=%d nj=%d j=%d n=%d: %s\\n", n_in, nj, j, n, e.what());'
old2 = '"mmvq_cols: type=%d n_in=%d n_out=%d nj=%d j=%d n=%d: %s\n", m.type, m.n_in, m.n_out, nj, j, n, e.what());'
new2 = '"mmvq_cols: type=%d n_in=%d n_out=%d nj=%d j=%d n=%d: %s\\n", m.type, m.n_in, m.n_out, nj, j, n, e.what());'
for o, n in ((old1, new1), (old2, new2)):
    c = s.count(o)
    assert c == 1, (c, o[:50])
    s = s.replace(o, n)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("fixed quotes")
