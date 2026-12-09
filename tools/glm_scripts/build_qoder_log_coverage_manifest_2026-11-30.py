#!/usr/bin/env python3
"""Проверить docs coverage и собрать delete candidates для #66."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from typing import Any

DEFAULT_SUMMARIES = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-30_session/qoder-log-coverage/summaries.json")
DEFAULT_DOCS = Path(r"C:/Projects/Strata-3060Ti/docs/meta/qoder-log-coverage-2026-11-30.md")
DEFAULT_OUT = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-30_session/qoder-log-coverage")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(summaries: dict[str, Any], docs_path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    docs_text = docs_path.read_text(encoding="utf-8")
    docs_sha = sha256(docs_path)
    objects = []
    candidates = []
    for row in summaries["rows"]:
        summary = row.get("summary")
        if row["coverageStatus"] == "missing":
            objects.append({**row, "docsCoverage": "excluded-missing"})
            continue
        checks = {
            "objectIdInDocs": row["objectId"] in docs_text,
            "shaInDocs": bool(summary and summary["sha256"] and summary["sha256"] in docs_text),
            "hasFiles": bool(summary and summary["fileCount"] > 0),
            "noParseErrors": bool(summary and summary["parseErrors"] == 0),
            "noWalkErrors": bool(summary and summary["walkErrors"] == 0),
        }
        status = "covered" if all(checks.values()) else "blocked"
        objects.append({**row, "docsCoverage": status, "coverageChecks": checks})
        if status == "covered":
            candidates.append({
                "objectId": row["objectId"],
                "path": row["path"],
                "kind": row["kind"],
                "bytes": summary["bytes"],
                "sha256": summary["sha256"],
                "fileCount": summary["fileCount"],
                "ageDays": row.get("ageDays"),
            })
    blocked = [row for row in objects if row["docsCoverage"] == "blocked"]
    manifest = {
        "schemaVersion": 1,
        "taskId": "QODER-LOG-CLEANUP",
        "status": "PASS" if not blocked else "BLOCKED",
        "docs": {"path": str(docs_path), "sha256": docs_sha},
        "scope": "operational metadata, SHA-256, event/error aggregates; prompts/message bodies/tool outputs excluded",
        "counts": {
            "total": len(objects),
            "covered": len(candidates),
            "excludedMissing": sum(row["docsCoverage"] == "excluded-missing" for row in objects),
            "blocked": len(blocked),
            "candidateBytes": sum(row["bytes"] for row in candidates),
        },
        "objects": objects,
    }
    delete_list = {
        "taskId": "QODER-LOG-CLEANUP",
        "confirmationRequired": True,
        "coverageManifestSha256": None,
        "count": len(candidates),
        "bytes": sum(row["bytes"] for row in candidates),
        "candidates": candidates,
    }
    return manifest, delete_list


def selftest() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        docs = root / "docs.md"
        docs.write_text("qoder-log-001 abc123", encoding="utf-8")
        summaries = {"rows": [
            {"objectId": "qoder-log-001", "path": "C:/a", "kind": "qoder-logs", "coverageStatus": "summarized", "summary": {"sha256": "abc123", "fileCount": 1, "bytes": 10, "parseErrors": 0, "walkErrors": 0}},
            {"objectId": "qoder-log-002", "path": "C:/missing", "kind": "qoder-logs", "coverageStatus": "missing", "summary": None},
        ]}
        manifest, candidates = build(summaries, docs)
        assert manifest["status"] == "PASS"
        assert candidates["count"] == 1 and candidates["bytes"] == 10
    print("QODER_LOG_COVERAGE_MANIFEST_SELFTEST_PASS")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--summaries", type=Path, default=DEFAULT_SUMMARIES)
    parser.add_argument("--docs", type=Path, default=DEFAULT_DOCS)
    parser.add_argument("--out-manifest", type=Path)
    parser.add_argument("--out-delete-list", type=Path)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    summaries = json.loads(args.summaries.read_text(encoding="utf-8"))
    manifest, delete_list = build(summaries, args.docs)
    out_manifest = args.out_manifest or DEFAULT_OUT / "coverage-manifest.json"
    out_delete = args.out_delete_list or DEFAULT_OUT / "delete-candidates.json"
    manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    out_manifest.write_bytes(manifest_bytes)
    delete_list["coverageManifestSha256"] = hashlib.sha256(manifest_bytes).hexdigest()
    out_delete.write_bytes((json.dumps(delete_list, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(json.dumps({"status": manifest["status"], "counts": manifest["counts"]}, ensure_ascii=False, indent=2))
    return 0 if manifest["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
