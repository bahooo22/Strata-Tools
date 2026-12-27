import struct, sys, collections
p = sys.argv[1]
f = open(p, "rb")
magic, ver, n_tensors, n_kv = struct.unpack("<4sIQQ", f.read(24))
def rd_str():
    n, = struct.unpack("<Q", f.read(8)); return f.read(n).decode("utf-8", "replace")
def rd_val(t):
    if t == 8: return rd_str()
    if t == 9:
        et, n = struct.unpack("<IQ", f.read(12)); return [rd_val(et) for _ in range(n)]
    fmt = {0:"<B",1:"<b",2:"<H",3:"<h",4:"<I",5:"<i",6:"<f",7:"<B",10:"<Q",11:"<q",12:"<d"}[t]
    return struct.unpack(fmt, f.read(struct.calcsize(fmt)))[0]
for _ in range(n_kv):
    rd_str(); t, = struct.unpack("<I", f.read(4)); rd_val(t)
TYPES = {0:"F32",1:"F16",2:"Q4_0",3:"Q4_1",6:"Q5_0",7:"Q5_1",8:"Q8_0",9:"Q8_1",10:"Q2_K",11:"Q3_K",12:"Q4_K",13:"Q5_K",14:"Q6_K",15:"Q8_K",16:"IQ2_XXS",17:"IQ2_XS",18:"IQ3_XXS",19:"IQ1_S",20:"IQ4_NL",21:"IQ3_S",22:"IQ2_S",23:"IQ4_XS",24:"I8",25:"I16",26:"I32",27:"I64",28:"F64",29:"IQ1_M",30:"BF16"}
agg = collections.defaultdict(lambda: collections.Counter())
for _ in range(n_tensors):
    name = rd_str(); nd, = struct.unpack("<I", f.read(4)); dims = struct.unpack("<" + "Q"*nd, f.read(8*nd)); t, = struct.unpack("<I", f.read(4)); off, = struct.unpack("<Q", f.read(8))
    grp = name.split(".")[0] if not name.startswith("blk.") else "blk." + ".".join(name.split(".")[2:4])
    agg[grp][TYPES.get(t, str(t))] += 1
for g in sorted(agg):
    print(g, dict(agg[g]))
