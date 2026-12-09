#!/usr/bin/env bash
# 1) маркеры патча в настоящем носителе (ggml-cuda.dll, а не тонкий llama-server.exe-шейдер);
# 2) из чего собран опубликованный комплект и какой командой; 3) какие arch доказаны.
set -u
ROOT="C:/Projects/Strata-3060Ti"
DLL="$ROOT/llama-kit/build-kit-cold/bin/ggml-cuda.dll"
TEST="$ROOT/llama-kit/build-kit-cold/bin/test-cuda-upload-stream.exe"
say() { echo "$@"; }

say "== A. маркеры в ggml-cuda.dll (upload-stream живёт там) =="
mt=$(date -r "$DLL" '+%F %H:%M'); sz=$(stat -c %s "$DLL")
say "dll: $mt, $sz байт"
for tok in 'GGML_CUDA_UPLOAD_STREAM' 'upload stream' 'n_copies' 'cudaStreamCreate' 'cudaEventRecord'; do
  c=$(grep -a -c -F "$tok" "$DLL" 2>/dev/null); rc=$?
  say "  [$tok] rc=$rc hits=$c"
done
say "-- те же маркеры в дереве kit-all-sync (первичник) --"
git -C "$ROOT/llama-kit" grep -l -E 'GGML_CUDA_UPLOAD_STREAM|upload_stream' kit-all-sync -- ggml src 2>&1 | sed 's/^/  /'

say ""
say "== B. что за комплект лежит в dist и чем собран =="
python -X utf8 - <<'PY'
import json, pathlib, datetime
root = pathlib.Path("C:/Projects/Strata-3060Ti/dist")
for name in ("gpu-infer-kit-measures/build-measure.json",
             "gpu-infer-kit-measures/kit-weight.json",
             "gpu-infer-kit/elf-proof.json",
             "gpu-infer-kit/runtime-deps.json"):
    p = root / name
    if not p.exists():
        print(f"--- {name}: НЕТ"); continue
    print(f"--- {name} ({datetime.datetime.fromtimestamp(p.stat().st_mtime):%F %H:%M})")
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        print("   не читается как JSON:", type(e).__name__); continue
    s = json.dumps(d, ensure_ascii=False)[:1200]
    print("  ", s)
zip_ = sorted(root.glob("*.zip"), key=lambda x: x.stat().st_mtime, reverse=True)[:4]
for z in zip_:
    print(f"zip {z.name} {datetime.datetime.fromtimestamp(z.stat().st_mtime):%F %H:%M} {z.stat().st_size/1e6:.1f} МБ")
log = root / "gpu-infer-kit-measures/pack.log"
if log.exists():
    print("--- pack.log первые 12 строк:")
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines()[:12]:
        print("   ", line[:160])
PY

say ""
say "== C. скрипты-сборщики комплекта =="
ls -1 "$ROOT/harness/kit/run" 2>&1 | sed 's/^/  harness\/kit\/run: /'
grep -rl -E 'gpu-infer-kit' "$ROOT/harness" "$ROOT/engine/packaging" 2>/dev/null | head -12 | sed 's/^/  /'
ls -1 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts" | grep -i -E 'kit322|pack_kit|build_kit' | sed 's/^/  glm: /'
