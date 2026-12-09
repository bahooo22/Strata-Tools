from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path, PurePosixPath


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def safe_rel(value: str) -> str:
    rel = PurePosixPath(value)
    if rel.is_absolute() or not rel.parts or any(part in ("..", "") for part in rel.parts):
        raise ValueError(f"unsafe relative path: {value!r}")
    return rel.as_posix()


def manifest(root: Path) -> dict[str, dict[str, object]]:
    out: dict[str, dict[str, object]] = {}
    for path in sorted(root.rglob("*"), key=lambda item: item.as_posix()):
        if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts or ".pytest_cache" in path.parts or path.suffix in (".pyc", ".pyo"):
            continue
        rel = safe_rel(path.relative_to(root).as_posix())
        out[rel] = {"size": path.stat().st_size, "sha256": sha256(path)}
    return out


def load_manifest(path: Path) -> dict[str, dict[str, object]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data.get("files") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise ValueError("manifest must contain a files list")
    out: dict[str, dict[str, object]] = {}
    for row in rows:
        rel = safe_rel(str(row["path"]))
        out[rel] = {"size": int(row["size"]), "sha256": str(row["sha256"])}
    return out


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def snapshot(root: Path, out: Path) -> int:
    rows = [{"path": rel, **row} for rel, row in sorted(manifest(root).items())]
    write_json(out, {"root": str(root.resolve()), "files": rows})
    print(json.dumps({"files": len(rows), "out": str(out)}, ensure_ascii=False))
    return 0


def atomic_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".delivery-tmp")
    shutil.copyfile(src, tmp)
    os.replace(tmp, dst)


def target_path(root: Path, rel: str) -> Path:
    path = root.joinpath(*PurePosixPath(safe_rel(rel)).parts)
    if path.is_symlink() or not path.parent.resolve().is_relative_to(root):
        raise ValueError(f"unsafe delivery target: {rel}")
    return path


def changes(old: dict[str, dict[str, object]], new: dict[str, dict[str, object]]) -> list[dict[str, object]]:
    rows = []
    for rel in sorted(set(old) | set(new)):
        before, after = old.get(rel), new.get(rel)
        if before == after:
            continue
        status = "added" if before is None else "deleted" if after is None else "modified"
        rows.append({"path": rel, "status": status, "old": before, "new": after})
    return rows


def deliver(args: argparse.Namespace) -> int:
    candidate = Path(args.candidate).resolve()
    canonical = Path(args.canonical).resolve()
    baseline_path = Path(args.baseline).resolve()
    artifacts = Path(args.artifacts).resolve()
    n_report = Path(args.n_report).resolve()
    acceptance_path = Path(args.acceptance).resolve()
    if not candidate.is_dir() or not canonical.is_dir():
        raise SystemExit("candidate and canonical directories are required")
    if args.require_git:
        inside = subprocess.run(["git", "-C", str(canonical), "rev-parse", "--is-inside-work-tree"],
                                capture_output=True, text=True, check=False)
        status = subprocess.run(["git", "-C", str(canonical), "status", "--porcelain"],
                                capture_output=True, text=True, check=False)
        if inside.returncode != 0 or inside.stdout.strip() != "true":
            raise SystemExit("canonical docs is not a Git worktree")
        if status.returncode != 0 or status.stdout.strip():
            raise SystemExit("canonical docs Git worktree is not clean")
    if sha256(n_report) != args.n_sha256:
        raise SystemExit("N report SHA-256 mismatch")
    if args.n_verdict not in n_report.read_text(encoding="utf-8"):
        raise SystemExit("N verdict not found in report")
    acceptance = json.loads(acceptance_path.read_text(encoding="utf-8"))
    if acceptance.get("passed") is not True or acceptance.get("phase") != "final":
        raise SystemExit("final acceptance summary is not green")

    old = load_manifest(baseline_path)
    new = manifest(candidate)
    diff = changes(old, new)
    deleted = [row["path"] for row in diff if row["status"] == "deleted"]
    if deleted and not args.allow_delete:
        raise SystemExit("candidate deletes files; --allow-delete is required: " + ", ".join(deleted))
    backup_dir = artifacts / "delivery-backup"
    payload = {
        "candidate": str(candidate),
        "canonical": str(canonical),
        "baseline": str(baseline_path),
        "n_report": str(n_report),
        "n_sha256": args.n_sha256,
        "n_verdict": args.n_verdict,
        "acceptance": str(acceptance_path),
        "backup_dir": str(backup_dir),
        "changes": diff,
    }
    output = artifacts / "delivery-manifest.json"
    if not args.apply:
        write_json(output, payload)
        print(json.dumps({"mode": "dry-run", "changes": len(diff), "manifest": str(output)}, ensure_ascii=False))
        return 0

    for row in diff:
        rel = str(row["path"])
        dst = target_path(canonical, rel)
        if row["old"] is not None:
            src = dst
            if not src.is_file() or sha256(src) != row["old"]["sha256"]:
                raise SystemExit(f"canonical changed since baseline: {rel}")
            backup = backup_dir.joinpath(*PurePosixPath(rel).parts)
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, backup)
        if row["status"] == "deleted":
            dst.unlink()
        else:
            atomic_copy(target_path(candidate, rel), dst)
    write_json(output, payload)
    print(json.dumps({"mode": "apply", "changes": len(diff), "manifest": str(output)}, ensure_ascii=False))
    return 0


def rollback(args: argparse.Namespace) -> int:
    manifest_path = Path(args.rollback).resolve()
    canonical = Path(args.canonical).resolve()
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    backup_dir = Path(str(data["backup_dir"])).resolve()
    rows = list(data.get("changes") or [])
    if not args.apply:
        print(json.dumps({"mode": "dry-run", "changes": len(rows), "manifest": str(manifest_path)}, ensure_ascii=False))
        return 0
    failures = []
    for row in rows:
        rel = safe_rel(str(row["path"]))
        dst = target_path(canonical, rel)
        if row["new"] is not None:
            if not dst.is_file() or sha256(dst) != row["new"]["sha256"]:
                failures.append(rel)
                continue
        if row["old"] is None:
            dst.unlink()
        else:
            backup = target_path(backup_dir, rel)
            if not backup.is_file() or sha256(backup) != row["old"]["sha256"]:
                failures.append(rel)
                continue
            atomic_copy(backup, dst)
    print(json.dumps({"mode": "apply", "changes": len(rows), "failures": failures}, ensure_ascii=False))
    return 1 if failures else 0


def selftest() -> int:
    import tempfile
    with tempfile.TemporaryDirectory(prefix="docs-delivery-selftest-") as td:
        root = Path(td)
        canonical = root / "canonical"
        candidate = root / "candidate"
        artifacts = root / "artifacts"
        canonical.mkdir()
        candidate.mkdir()
        (canonical / "a.txt").write_text("old\n", encoding="utf-8")
        (candidate / "a.txt").write_text("new\n", encoding="utf-8")
        (candidate / "b.txt").write_text("added\n", encoding="utf-8")
        baseline = artifacts / "baseline.json"
        write_json(baseline, {"files": [{"path": "a.txt", **manifest(canonical)["a.txt"]}]})
        n_report = artifacts / "N.md"
        n_report.write_text("APPROVED\n", encoding="utf-8")
        acceptance = artifacts / "accept-final.json"
        write_json(acceptance, {"phase": "final", "passed": True})
        args = argparse.Namespace(
            candidate=str(candidate), canonical=str(canonical), baseline=str(baseline),
            artifacts=str(artifacts), n_report=str(n_report), n_sha256=sha256(n_report),
            n_verdict="APPROVED", acceptance=str(acceptance), allow_delete=False, apply=False,
            require_git=False,
        )
        if deliver(args) != 0:
            return 1
        args.apply = True
        if deliver(args) != 0:
            return 1
        if (canonical / "a.txt").read_text(encoding="utf-8") != "new\n" or not (canonical / "b.txt").is_file():
            return 1
        rollback_args = argparse.Namespace(rollback=str(artifacts / "delivery-manifest.json"),
                                           canonical=str(canonical), apply=True)
        if rollback(rollback_args) != 0:
            return 1
        if (canonical / "a.txt").read_text(encoding="utf-8") != "old\n" or (canonical / "b.txt").exists():
            return 1
        snap = artifacts / "baseline-snapshot.json"
        if snapshot(canonical, snap) != 0:
            return 1
        if load_manifest(snap) != manifest(canonical):
            return 1
        (canonical / "c.txt").write_text("late\n", encoding="utf-8")
        if load_manifest(snap) == manifest(canonical):
            return 1
    print("delivery selftest PASS: dry-run, apply, rollback, snapshot")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate")
    parser.add_argument("--canonical")
    parser.add_argument("--baseline")
    parser.add_argument("--artifacts")
    parser.add_argument("--n-report")
    parser.add_argument("--n-sha256")
    parser.add_argument("--n-verdict")
    parser.add_argument("--acceptance")
    parser.add_argument("--allow-delete", action="store_true")
    parser.add_argument("--require-git", action="store_true")
    parser.add_argument("--rollback")
    parser.add_argument("--snapshot")
    parser.add_argument("--out")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    if args.rollback:
        if not args.canonical:
            parser.error("--rollback requires --canonical")
        return rollback(args)
    if args.snapshot:
        if not args.out:
            parser.error("--snapshot requires --out")
        return snapshot(Path(args.snapshot), Path(args.out))
    required = ("candidate", "canonical", "baseline", "artifacts", "n_report", "n_sha256", "n_verdict", "acceptance")
    missing = [name for name in required if not getattr(args, name)]
    if missing:
        parser.error("required: " + ", ".join("--" + name.replace("_", "-") for name in missing))
    return deliver(args)


if __name__ == "__main__":
    raise SystemExit(main())
