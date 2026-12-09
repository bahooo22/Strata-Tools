"""Захват реального GGUF-заголовка через HF range для q36 fixture."""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--file", required=True)
    ap.add_argument("--revision")
    ap.add_argument("--out", required=True)
    ap.add_argument("--reader", required=True)
    ap.add_argument("--bytes", type=int, default=16 * 1024 * 1024)
    ap.add_argument("--workdir", required=True)
    args = ap.parse_args()

    headers = {"User-Agent": "strata-merge-prep"}
    revision = args.revision
    if not revision:
        api = "https://huggingface.co/api/models/" + args.repo
        with urllib.request.urlopen(urllib.request.Request(api, headers=headers), timeout=60) as response:
            revision = json.load(response)["sha"]
    url = f"https://huggingface.co/{args.repo}/resolve/{revision}/" + urllib.parse.quote(args.file)
    headers["Range"] = f"bytes=0-{args.bytes - 1}"
    work = Path(args.workdir)
    work.mkdir(parents=True, exist_ok=True)
    partial = work / (args.file + ".partial")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120) as response, partial.open("wb") as out:
            if response.status != 206:
                raise RuntimeError(f"HF вернул status={response.status}, нужен range 206")
            content_range = response.headers.get("Content-Range", "")
            if not content_range.startswith("bytes 0-"):
                raise RuntimeError(f"HF вернул Content-Range={content_range!r}")
            left = args.bytes
            while left:
                chunk = response.read(min(left, 1024 * 1024))
                if not chunk:
                    raise RuntimeError("range-ответ закончился раньше запрошенных байт")
                out.write(chunk)
                left -= len(chunk)
        if partial.read_bytes()[:4] != b"GGUF":
            raise RuntimeError("захваченный файл не начинается с GGUF")

        spec = importlib.util.spec_from_file_location("strata_gguf_reader", args.reader)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        gguf = module.GGUFFile(partial)
        if gguf.metadata.get("general.architecture") != "qwen35moe":
            raise RuntimeError(f"архитектура={gguf.metadata.get('general.architecture')!r}, ожидалась qwen35moe")
        fixture = {
            "architecture": gguf.metadata["general.architecture"],
            "bytes_read": args.bytes,
            "file": args.file,
            "header_bytes": gguf.data_start,
            "repo": args.repo,
            "revision": revision,
            "tensor_count": len(gguf.tensors),
            "tensors": {t.name: {"shape": t.shape, "type": t.type_id} for t in sorted(gguf.tensors, key=lambda x: x.name)},
        }
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(fixture, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(json.dumps({"out": str(out), "revision": revision, "header_bytes": gguf.data_start,
                          "tensor_count": len(gguf.tensors)}, ensure_ascii=False))
        partial.unlink()
        return 0
    finally:
        partial.unlink(missing_ok=True)
        try:
            work.rmdir()
        except OSError:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
