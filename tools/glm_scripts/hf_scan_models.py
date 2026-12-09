"""Поиск свежих GGUF-моделей Qwen3.6-35B-A3B на HF и проверка их заголовков без скачивания.

    python hf_scan_models.py [--query "..."] [--min-gib 15] [--max-per-repo 2]

Для каждого репозитория берёт не больше двух файлов Q4+ (предпочитая Q5_K_M и Q4_K_M) и гоняет
hf_header_probe.py (Range 96 МиБ). Печатает строку на файл: репозиторий, файл, размер, архитектура,
эксперты, ssm_alpha/beta, MTP, вердикт Страты.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import urllib.parse
import urllib.request

HERE = pathlib.Path(__file__).parent
PROBE = HERE / "hf_header_probe.py"
GGUF_PROBE = HERE / "gguf_probe.py"
TMP = pathlib.Path(r"E:\tmp\gguf_headers")

PREFER = ["Q5_K_M", "Q5_K_S", "Q4_K_M", "Q4_K_S", "IQ4_XS", "Q4_K", "Q5_K", "Q6_K"]
SKIP = re.compile(r"(mmproj|bf16|f16|f32|imatrix)", re.IGNORECASE)


def api(url: str) -> dict | list:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.load(r)


def find_repos(query: str, limit: int = 40) -> list[str]:
    data = api("https://huggingface.co/api/models?search=" + urllib.parse.quote(query) +
               f"&limit={limit}&sort=downloads&direction=-1")
    return [m["modelId"] for m in data]


def gguf_files(repo: str) -> list[dict]:
    try:
        data = api(f"https://huggingface.co/api/models/{repo}/tree/main?recursive=false")
    except Exception:
        return []
    out = []
    for f in data:
        p = f.get("path", "")
        if f.get("type") == "file" and p.lower().endswith(".gguf") and not SKIP.search(p):
            out.append({"path": p, "size": f.get("size", 0)})
    return out


def pick(files: list[dict], min_bytes: int, max_n: int) -> list[dict]:
    chosen: list[dict] = []
    used: set[str] = set()
    for pref in PREFER:
        for f in files:
            if pref in f["path"] and f["size"] >= min_bytes and pref not in used:
                chosen.append(f)
                used.add(pref)
                if len(chosen) >= max_n:
                    return chosen
    return chosen


def parse_probe(text: str) -> dict:
    out: dict = {}
    m = re.search(r"general\.architecture: (\S+)", text)
    if m:
        out["arch"] = m.group(1)
    m = re.search(r"block_count = (\d+)", text)
    if m:
        out["blocks"] = int(m.group(1))
    m = re.search(r"пары квантов экспертов \(gate/up, down\): (\[.*\])", text)
    if m:
        out["experts"] = m.group(1)
    if "MTP/nextn-ключей метаданных: 0" in text:
        out["mtp"] = "нет"
    elif "MTP/nextn-ключей метаданных:" in text:
        out["mtp"] = "да"
    if "Strata (сборка с Q6K_EXPERTS=ON): берёт все" in text:
        out["strata"] = "да"
    elif "Strata: отказ" in text:
        m = re.search(r"Strata: отказ на самом раннем слое blk\.(\d+) \(gate (\S+) / down (\S+)\)", text)
        out["strata"] = f"нет ({m.group(2)}/{m.group(3)} с blk.{m.group(1)})" if m else "нет"
    elif "заголовок не читается" in text or "requires" in text:
        out["strata"] = "заголовок не разобран"
    return out


def f32_bad(path: pathlib.Path) -> list[tuple[str, str]]:
    code = (
        "import sys, pathlib\n"
        "sys.path.insert(0, r'E:\\eXample\\Documents\\Source\\Github\\Fork\\Strata\\tools')\n"
        "from gguf_reader import GGUFFile\n"
        "from collections import Counter\n"
        "g = GGUFFile(pathlib.Path(sys.argv[1]))\n"
        "T = ('attn_norm.weight','post_attention_norm.weight','ssm_alpha.weight','ssm_beta.weight',\n"
        "     'ssm_dt.bias','ssm_a','ssm_conv1d.weight','ssm_norm.weight','attn_q_norm.weight',\n"
        "     'attn_k_norm.weight','ffn_gate_inp.weight')\n"
        "bad = [(t.name, t.type_name) for t in g.tensors\n"
        "       if t.name.split('.', 2)[-1] in T and t.type_name not in ('F32','BF16','F16','Q8_0','IQ4_XS')]\n"
        "print(Counter(t for _, t in bad)); print(bad[:4])\n"
    )
    r = subprocess.run([sys.executable, "-c", code, str(path)], capture_output=True, text=True, timeout=120)
    return [(line.strip(), "") for line in r.stdout.splitlines()]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--query", default="Qwen3.6-35B-A3B")
    ap.add_argument("--queries", default="", help="несколько запросов через ';'")
    ap.add_argument("--require", default="", help="regex по имени репозитория (бесцензурные)")
    ap.add_argument("--min-gib", type=float, default=15.0)
    ap.add_argument("--max-per-repo", type=int, default=2)
    a = ap.parse_args()
    min_bytes = int(a.min_gib * 2**30)
    queries = [q.strip() for q in a.queries.split(";") if q.strip()] or [a.query]
    require = re.compile(a.require, re.IGNORECASE) if a.require else None

    seen: set[str] = set()
    rows: list[dict] = []
    repos: list[str] = []
    for q in queries:
        for repo in find_repos(q):
            if repo not in seen:
                seen.add(repo)
                repos.append(repo)
    if require:
        repos = [r for r in repos if require.search(r)]
    print(f"репозиториев после фильтра: {len(repos)}", flush=True)
    for repo in repos:
        files = gguf_files(repo)
        if not files:
            continue
        for f in pick(files, min_bytes, a.max_per_repo):
            print(f"\n== {repo}/{f['path']} ({f['size']/2**30:.2f} GiB)", flush=True)
            r = subprocess.run([sys.executable, str(PROBE), repo, f["path"]], capture_output=True, text=True,
                               timeout=600)
            text = r.stdout + r.stderr
            info = parse_probe(text)
            head = TMP / (hashlib.sha1(repo.encode()).hexdigest()[:8] + "_" +
                          pathlib.Path(f["path"]).stem + ".header.gguf")
            bad = f32_bad(head) if head.exists() else []
            row = {"repo": repo, "file": f["path"], "gib": round(f["size"] / 2**30, 2),
                   "arch": info.get("arch", "?"), "blocks": info.get("blocks"), "mtp": info.get("mtp", "?"),
                   "experts": info.get("experts", "?"), "strata": info.get("strata", "?"),
                   "f32_bad": bad[0] if bad else ""}
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
    out = pathlib.Path(r"E:\tmp") / "hf-model-scan.jsonl"
    with out.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"\nвсего файлов: {len(rows)}; журнал: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
