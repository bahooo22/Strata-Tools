import io
p = "C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine/src/nemotron/nemotron_gpu.cu"
s = io.open(p, encoding="utf-8").read()
old = """    {
        std::vector<int> fill(cnt_ex);
        for (int64_t i = 0; i < n; ++i) {"""
new = """    if (moe_mode == 3) {
        // diagnostic: the same pairs in the original (token, top-k) order, no grouping
        for (int64_t r = 0; r < pairs; ++r) {
            list_tok[(size_t)r] = (int)(r / used);
            list_w[(size_t)r] = w_host_b[(size_t)r];
        }
    } else {
        std::vector<int> fill(cnt_ex);
        for (int64_t i = 0; i < n; ++i) {"""
assert s.count(old) == 1
s = s.replace(old, new)
old2 = """                list_w[dst] = w_host_b[p];
            }
        }
    }"""
new2 = """                list_w[dst] = w_host_b[p];
            }
        }
    }"""
assert s.count(old2) == 1
s = s.replace(old2, new2)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("mode 3 added")
