#!/usr/bin/env python3
"""Unit tests для metadata-only Qoder log index; запускаются только A."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import build_qoder_log_index as index


class QoderLogIndexTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.projects = self.base / "projects"
        self.projects.mkdir()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write(self, relative: str, content: str | bytes, mtime: float | None = None) -> Path:
        path = self.base / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = content.encode("utf-8") if isinstance(content, str) else content
        path.write_bytes(raw)
        if mtime is not None:
            os.utime(path, (mtime, mtime))
        return path

    def fixture_project(self) -> Path:
        self.write("projects/strata-one/a.jsonl", "RAW-SENTINAL-A", mtime=1700000000)
        self.write("projects/strata-one/b.JSONL", "BBB", mtime=1700000001)
        self.write("projects/strata-one/other.txt", "OTHER", mtime=1700000002)
        self.write("projects/strata-one/session-1/nested.bin", "NESTED!", mtime=1700000003)
        self.write("projects/strata-one/subagents/agent.jsonl", "AGENT-DATA", mtime=1700000004)
        self.write("projects/strata-one/compression-v2/blob.dat", "COMPRESSED", mtime=1700000005)
        (self.projects / "empty-project").mkdir()
        project = self.projects / "strata-one"
        for path in (project, project / "session-1", project / "subagents", project / "compression-v2"):
            os.utime(path, (1700000005, 1700000005))
        return project

    def test_counts_bytes_and_metadata_only(self) -> None:
        self.fixture_project()
        original_read = Path.read_bytes
        original_text = Path.read_text

        def guarded_bytes(path: Path) -> bytes:
            if path.suffix.lower() == ".jsonl" or path.name == "state.json":
                raise AssertionError("raw file read: %s" % path.name)
            return original_read(path)

        def guarded_text(path: Path, *args, **kwargs):
            if path.suffix.lower() == ".jsonl" or path.name == "state.json":
                raise AssertionError("raw file read: %s" % path.name)
            return original_text(path, *args, **kwargs)

        with mock.patch.object(Path, "read_bytes", guarded_bytes), mock.patch.object(Path, "read_text", guarded_text):
            document = index.build_projects(self.projects)
        rows = {item["slug"]: item for item in document["projects"]}
        row = rows["strata-one"]
        self.assertEqual(2, row["jsonlCount"])
        self.assertEqual(len("RAW-SENTINAL-A") + len("BBB"), row["jsonlBytes"])
        self.assertEqual(1, row["sessionSidecarDirs"])
        self.assertEqual(1, row["subagentsDirs"])
        self.assertEqual(1, row["compressionV2Dirs"])
        self.assertEqual(4, row["otherFileCount"])
        self.assertEqual(len("OTHER") + len("NESTED!") + len("AGENT-DATA") + len("COMPRESSED"), row["otherFileBytes"])
        self.assertEqual("2023-11-14T22:13:25Z", row["latestMtime"])
        self.assertIs(False, document["readContents"])
        self.assertEqual(["empty-project", "strata-one"], [item["slug"] for item in document["projects"]])
        self.assertNotIn("RAW-SENTINAL-A", json.dumps(document, ensure_ascii=False))

    def test_external_symlink_is_skipped_and_counted(self) -> None:
        self.fixture_project()
        outside = self.base / "outside.jsonl"
        outside.write_bytes(b"OUTSIDE")
        link = self.projects / "strata-one" / "external.jsonl"
        try:
            link.symlink_to(outside)
        except OSError as exc:
            self.skipTest("symlink недоступен: %s" % exc)
        row = index.build_projects(self.projects)["projects"][1]
        self.assertEqual(2, row["jsonlCount"])
        self.assertEqual(1, row["skippedExternalSymlinks"])

    def test_projects_deterministic_and_check_drift(self) -> None:
        source = self.fixture_project()
        first = index.json_bytes(index.build_projects(self.projects))
        second = index.json_bytes(index.build_projects(self.projects))
        self.assertEqual(first, second)
        out = self.base / "project-index.json"
        index.write_outputs({out: first}, self.base)
        self.assertEqual([], index.output_drift({out: first}, self.base))
        (source / "a.jsonl").write_bytes(b"size-changed")
        changed = index.json_bytes(index.build_projects(self.projects))
        self.assertEqual([out], index.output_drift({out: changed}, self.base))
        self.assertEqual(first, out.read_bytes())

    def test_projects_check_drift_result_is_json_serializable(self) -> None:
        self.fixture_project()
        out = self.base / "project-index.json"
        out.write_bytes(b"stale")
        args = argparse.Namespace(root=self.projects, out=out, check=True)
        with mock.patch.object(index.sys, "stderr", new=io.StringIO()):
            result = index.cmd_projects(args)
        self.assertEqual("blocked", result["result"])
        self.assertEqual([str(out)], result["drift"])
        self.assertEqual([str(out)], json.loads(json.dumps(result))["drift"])

    def metadata_inputs(self) -> tuple[Path, Path]:
        inventory = self.write("drive-inventory.json", json.dumps({
            "date": "2026-11-28",
            "drives": ["C:", "E:"],
            "readContents": False,
            "rows": [
                {"drive": "C:", "path": "C:/Users/alice/private", "files": 10, "dirs": 2, "bytes": 100, "errors": 1},
                {"drive": "E:", "path": "E:/Temp/qoder-cli", "files": 20, "dirs": 3, "bytes": 200, "errors": 0},
            ],
        }, ensure_ascii=False))
        projects = [
            {"slug": "E--Strata-3060Ti", "jsonlCount": 7, "jsonlBytes": 70, "sessionSidecarDirs": 2,
             "subagentsDirs": 1, "compressionV2Dirs": 1, "otherFileCount": 3, "otherFileBytes": 30,
             "latestMtime": "2026-11-28T00:00:00Z", "privatePath": "C:/Users/alice/secret"},
            {"slug": "github-desktop-bahooo", "jsonlCount": 1, "jsonlBytes": 10, "sessionSidecarDirs": 0,
             "subagentsDirs": 0, "compressionV2Dirs": 0, "otherFileCount": 0, "otherFileBytes": 0,
             "latestMtime": None},
            {"slug": "XSWITCHER", "jsonlCount": 2, "jsonlBytes": 20, "sessionSidecarDirs": 1,
             "subagentsDirs": 0, "compressionV2Dirs": 0, "otherFileCount": 1, "otherFileBytes": 5,
             "latestMtime": None},
            {"slug": "QODER-I18N", "jsonlCount": 3, "jsonlBytes": 30, "sessionSidecarDirs": 1,
             "subagentsDirs": 0, "compressionV2Dirs": 0, "otherFileCount": 0, "otherFileBytes": 0,
             "latestMtime": None},
            {"slug": "BaHooo-ReSharper.LanguagePack.ru", "jsonlCount": 4, "jsonlBytes": 40,
             "sessionSidecarDirs": 1, "subagentsDirs": 0, "compressionV2Dirs": 0,
             "otherFileCount": 0, "otherFileBytes": 0, "latestMtime": None},
        ]
        project_index = self.write("project-index.json", json.dumps({
            "schemaVersion": 1, "projects": projects,
        }, ensure_ascii=False))
        return inventory, project_index

    def test_summaries_totals_priority_and_no_private_paths(self) -> None:
        inventory, projects = self.metadata_inputs()
        outputs = index.build_summaries(inventory, projects)
        self.assertEqual({"qoder-log-index.json", "QODER_LOG_INDEX.md", "qoder-logs.md"}, {path.name for path in outputs})
        document = json.loads(outputs[Path("qoder-log-index.json")].decode("utf-8"))
        self.assertEqual(30, document["driveTotals"]["files"])
        self.assertEqual(300, document["driveTotals"]["bytes"])
        self.assertEqual(5, document["projectTotals"]["projects"])
        self.assertEqual(17, document["projectTotals"]["jsonlCount"])
        self.assertEqual(["Strata-3060Ti", "github-desktop-bahooo", "xswitcher", "Qoder-i18n", "BaHooo-ReSharper.LanguagePack.ru"],
                         [item["priority"] for item in document["priorityProjects"]])
        self.assertEqual(index.RETENTION_NOTE, document["retentionNote"])
        for source in document["sources"]:
            path = inventory if source["role"] == "driveInventory" else projects
            self.assertEqual(path.stat().st_size, source["bytes"])
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), source["sha256"])
        serialized = json.dumps(document, ensure_ascii=False)
        markdown = outputs[Path("QODER_LOG_INDEX.md")].decode("utf-8")
        self.assertNotIn("C:/Users/alice", serialized)
        self.assertNotIn("C:/Users/alice", markdown)
        self.assertNotIn("privatePath", serialized)
        self.assertIn("raw logs/cache/backups/superseded/session сохранены; moves/deletes 0", markdown)
        self.assertIn("| Приоритет | Проект |", markdown)

    def test_priority_matching_normalizes_separators(self) -> None:
        projects = [
            {"slug": "E--eXample-Documents-Source-Github-BaHooo-ReSharper-LanguagePack-ru"},
            {"slug": "Qoder_i18n"},
        ]
        selected = index.priority_projects(projects)
        self.assertEqual(["Qoder-i18n", "BaHooo-ReSharper.LanguagePack.ru"],
                         [item["priority"] for item in selected])

    def test_summaries_deterministic_and_check_drift(self) -> None:
        inventory, projects = self.metadata_inputs()
        first = index.build_summaries(inventory, projects)
        second = index.build_summaries(inventory, projects)
        self.assertEqual(first, second)
        glm = self.base / "glm"
        docs = self.base / "docs-meta"
        mapped = {
            glm / "qoder-log-index.json": first[Path("qoder-log-index.json")],
            glm / "QODER_LOG_INDEX.md": first[Path("QODER_LOG_INDEX.md")],
            docs / "qoder-logs.md": first[Path("qoder-logs.md")],
        }
        index.write_outputs(mapped, self.base)
        self.assertEqual([], index.output_drift(mapped, self.base))
        inventory.write_text(inventory.read_text(encoding="utf-8").replace('"files": 10', '"files": 11'), encoding="utf-8")
        changed = index.build_summaries(inventory, projects)
        changed_mapped = {
            glm / "qoder-log-index.json": changed[Path("qoder-log-index.json")],
            glm / "QODER_LOG_INDEX.md": changed[Path("QODER_LOG_INDEX.md")],
            docs / "qoder-logs.md": changed[Path("qoder-logs.md")],
        }
        self.assertEqual(sorted(mapped), sorted(index.output_drift(changed_mapped, self.base)))

    def test_drive_inventory_rejects_p_drive(self) -> None:
        inventory = self.write("bad-inventory.json", json.dumps({
            "drives": ["C:", "P:"], "rows": [],
        }))
        projects = self.write("projects.json", json.dumps({"projects": []}))
        with self.assertRaises(index.IndexErrorWorkflow):
            index.build_summaries(inventory, projects)


if __name__ == "__main__":
    unittest.main()
