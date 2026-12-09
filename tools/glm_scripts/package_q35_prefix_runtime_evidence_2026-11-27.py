from __future__ import annotations

import hashlib
import json
import pathlib
import shutil

SOURCE = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-27_session/prefix-runtime")
DEST = pathlib.Path(r"E:/tmp/cand-q35-prefix-boundary/docs/workflow/tasks/Q35-PREFIX-CACHE/evidence/runtime-2026-11-27")
SCRIPTS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts")
EXCLUDED_DIRS = {"harness-pre-H-patch", "evidence-pre-augmentation", "evidence-pre-token-reparse", "runner-archive"}
HARNESS = (
    "q35_prefix_cache_gate_2026-11-26.py",
    "run_q35_prefix_runtime_long_2026-11-27.py",
    "summarize_q35_prefix_runtime_2026-11-27.py",
    "recheck_q35_prefix_cancel_2026-11-27.py",
    "q35_prefix_cache_default_off_fallback_2026-11-27.py",
    "augment_q35_prefix_runtime_metadata_2026-11-27.py",
    "repair_q35_prefix_incomplete_archive_2026-11-27.py",
    "selftest_q35_prefix_runtime_harness_2026-11-27.py",
    "run_one_160k_2026-11-20.py",
    "serve_launcher_2026-11-19.py",
    "q35_route_matrix_2026-11-25.py",
    "q35_vram_reclaim_accept_2026-11-26.py",
)


def sha256(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    summary = json.loads((SOURCE / "runtime-summary.json").read_text(encoding="utf-8"))
    if summary.get("ok") is not True:
        raise RuntimeError("runtime summary is not PASS")
    if DEST.exists():
        raise RuntimeError(f"destination already exists: {DEST}")
    DEST.mkdir(parents=True)
    records = []
    for path in sorted(SOURCE.rglob("*")):
        if not path.is_file() or path.name == "evidence-sha256.json":
            continue
        rel = path.relative_to(SOURCE)
        if any(part in EXCLUDED_DIRS or part.endswith("-pre-repair") for part in rel.parts):
            continue
        target = DEST / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        source_sha = sha256(path)
        copy_sha = sha256(target)
        if source_sha != copy_sha:
            raise RuntimeError(f"copy hash mismatch: {rel}")
        records.append({"source": str(path), "path": str(rel), "bytes": path.stat().st_size,
                        "sha256": source_sha, "copySha256": copy_sha})
    harness_dir = DEST / "harness"
    harness_dir.mkdir()
    for name in HARNESS:
        source = SCRIPTS / name
        target = harness_dir / name
        shutil.copy2(source, target)
        records.append({"source": str(source), "path": f"harness/{name}", "bytes": source.stat().st_size,
                        "sha256": sha256(source), "copySha256": sha256(target)})
    manifest = {"taskId": "Q35-PREFIX-CACHE", "source": str(SOURCE), "destination": str(DEST),
                "runtimeOk": True, "files": records}
    (DEST / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "files": len(records), "destination": str(DEST)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
