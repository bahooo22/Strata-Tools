"""N: пара без/с `fit_idf` снята ОДНИМ маршрутом `--plan`, а не сравнением зонда с маршрутом.

Предыдущая моя мера (n102) фитила IDF в обход `--plan` и грузила записи через
`parse_inbox.build_index` напрямую; живой контроль A снят маршрутом `--plan`. Чтобы
единственной переменной остался `fit_idf`, здесь оба прогона идут через `inbox_autopilot.main`
на изолированной песочнице, а «без» сторона получает `fit_idf`-заглушку.

Артефакты: n103-route-pair.json + stdout/stderr каждого прогона в сеансовом каталоге.
"""
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

DOCS = Path("C:/Projects/Strata-3060Ti/docs")
HERE = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-03_session/log2md-fifth")
SANDBOX = Path("E:/tmp/n103")
CONV = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-03_session/log2md/out-real")
LIVE = DOCS / "inbox" / "LlamaStrata-3060Ti_2026-11-04_13-23.md"
DRIVER = SANDBOX / "nofit_driver.py"
ROW = re.compile(r"^([0-9a-f]{6})\s+(\S+)\s+(\S+)\s+([0-9.]+)\s+(.*)$")

DRIVER_TEXT = '''import sys
from pathlib import Path
DOCS = Path(sys.argv[1])
sys.path.insert(0, str(DOCS))
import inbox_autopilot as ia
ia.fit_idf = lambda entries: 0
raise SystemExit(ia.main(sys.argv[2:]))
'''


def sha(b):
    return hashlib.sha256(b).hexdigest()[:12]


def snapshot(root):
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            st = p.stat()
            out[str(p.relative_to(root))] = [st.st_size, int(st.st_mtime)]
    return out


def parse_stdout(text):
    rows, secs = [], Counter()
    for line in text.splitlines():
        m = ROW.match(line)
        if not m:
            continue
        rows.append(float(m.group(4)))
        tail = m.group(5)
        hit = re.search(r"->\s*([A-Za-z0-9_\-]+)/", tail)
        secs[hit.group(1) if hit else ("dup" if "—" in tail else "?")] += 1
    header = [l for l in text.splitlines() if "носителей" in l or "разложено" in l]
    return {"rows": len(rows), "nonzero": sum(1 for c in rows if c > 0),
            "hist": Counter(f"{c:.2f}" for c in rows).most_common(8),
            "sections": secs.most_common(12), "header": header[:3]}


def run(label, root, fit):
    if fit:
        cmd = [sys.executable, str(DOCS / "inbox_autopilot.py"), "--root", str(root), "--plan"]
    else:
        cmd = [sys.executable, str(DRIVER), str(DOCS), "--root", str(root), "--plan"]
    before = snapshot(root)
    t0 = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    secs_used = round(time.time() - t0, 1)
    after = snapshot(root)
    out_b = proc.stdout.encode("utf-8")
    err_b = proc.stderr.encode("utf-8")
    (HERE / f"n103-{label}-stdout.txt").write_bytes(out_b)
    (HERE / f"n103-{label}-stderr.txt").write_bytes(err_b)
    res = {"label": label, "fit": fit, "rc": proc.returncode, "secs": secs_used,
           "out_bytes": len(out_b), "out_sha": sha(out_b), "err_bytes": len(err_b),
           "sandbox_before": len(before), "sandbox_after": len(after),
           "sandbox_written": [k for k in after if before.get(k) != after[k]]}
    res.update(parse_stdout(proc.stdout))
    return res


def build():
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX)
    SANDBOX.mkdir(parents=True)
    DRIVER.write_text(DRIVER_TEXT, encoding="utf-8")
    conv_root = SANDBOX / "conv"
    live_root = SANDBOX / "live"
    for r in (conv_root / "inbox", live_root / "inbox"):
        r.mkdir(parents=True)
    for p in sorted(CONV.glob("*.md")):
        shutil.copy2(p, conv_root / "inbox" / p.name)
    shutil.copy2(LIVE, live_root / "inbox" / LIVE.name)
    return conv_root, live_root


def main():
    conv_root, live_root = build()
    res = {
        "captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "head_docs": subprocess.run(["git", "--no-optional-locks", "-C", str(DOCS), "rev-parse", "--short", "HEAD"],
                                    capture_output=True, text=True).stdout.strip(),
        "live_bytes": LIVE.stat().st_size,
        "conv_files": len(list((conv_root / "inbox").glob("*.md"))),
        "runs": [
            run("conv-fit", conv_root, True), run("conv-nofit", conv_root, False),
            run("live-fit", live_root, True), run("live-nofit", live_root, False),
        ],
    }
    dst = HERE / "n103-route-pair.json"
    dst.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    for r in res["runs"]:
        print(json.dumps({k: r[k] for k in ("label", "fit", "rc", "secs", "rows", "nonzero",
                                            "sections", "sandbox_written", "out_sha")},
                         ensure_ascii=False))
    print("written", dst)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
