import io, subprocess
p = "C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine/src/nemotron/nemotron_gpu.cu"
s = io.open(p, encoding="utf-8").read()

old_src = subprocess.run(["git", "-C", "C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217", "show",
                          "4bf7e3363:engine/src/nemotron/nemotron_gpu.cu"],
                         capture_output=True, text=True, check=True).stdout
a = old_src.index("void GpuForward::Impl::moe_batch(uint64_t il, int n) {")
b = old_src.index("void GpuForward::step_many(const int32_t* tokens, int n) {")
old_moe = old_src[a:b].replace("void GpuForward::Impl::moe_batch(uint64_t il, int n) {",
                               "void GpuForward::Impl::moe_batch_old(uint64_t il, int n) {")

marker = "void GpuForward::Impl::moe_batch(uint64_t il, int n) {\n"
assert s.count(marker) == 1, s.count(marker)
s = s.replace(marker, old_moe + marker)

switch = """void GpuForward::Impl::moe_batch(uint64_t il, int n) {
    static const int moe_mode = std::getenv("STRATA_NEMOTRON_MOE_MODE") ? std::atoi(std::getenv("STRATA_NEMOTRON_MOE_MODE")) : 1;
    if (moe_mode == 0) return moe_batch_old(il, n);
"""
s = s.replace(marker, switch)
s = s.replace("    void moe_batch(uint64_t il, int n);",
              "    void moe_batch(uint64_t il, int n);\n    void moe_batch_old(uint64_t il, int n);")
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("old moe mode added")
