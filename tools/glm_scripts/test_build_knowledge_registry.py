#!/usr/bin/env python3
"""Unit tests для build_knowledge_registry.py; запускаются только на приёмке A."""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import build_knowledge_registry as registry


class KnowledgeRegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.root = self.base / "glm"
        self.scripts = self.root / "scripts"
        self.out = self.base / "out"
        self.docs = self.base / "docs-meta"
        self.scripts.mkdir(parents=True)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write(self, relative: str, content: str | bytes, mtime: float | None = None) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = content.encode("utf-8") if isinstance(content, str) else content
        path.write_bytes(raw)
        if mtime is not None:
            os.utime(path, (mtime, mtime))
        return path

    def outputs(self, docs_out: Path | None = None) -> dict[Path, bytes]:
        return registry.build_outputs(self.root, self.out, docs_out)

    def document(self) -> dict:
        return json.loads(self.outputs()[self.out / "registry.json"].decode("utf-8"))

    def test_categories_and_project_tags(self) -> None:
        names = (
            "measure_latency.py",
            "build_bundle.py",
            "accept_gate.py",
            "audit_scan.py",
            "workflow_merge.py",
            "docs_registry.py",
            "cleanup_archive.py",
            "experiment_probe.py",
            "misc_other.py",
        )
        for name in names:
            self.write("scripts/" + name, '"""Описание."""\nVALUE = 1\n')
        self.write("scripts/strata_qwen_measure.py", '"""Описание Strata."""\nVALUE = 1\n')

        tools = {item["path"]: item for item in self.document()["tools"]}
        expected = {
            "measure_latency.py": "measure",
            "build_bundle.py": "build",
            "accept_gate.py": "accept",
            "audit_scan.py": "audit",
            "workflow_merge.py": "workflow",
            "docs_registry.py": "docs",
            "cleanup_archive.py": "cleanup",
            "experiment_probe.py": "experiment",
            "misc_other.py": "other",
        }
        for name, category in expected.items():
            self.assertEqual(category, tools["scripts/" + name]["category"])
        self.assertEqual(["strata"], tools["scripts/strata_qwen_measure.py"]["projects"])
        self.assertEqual(["docs"], tools["scripts/docs_registry.py"]["projects"])
        self.assertEqual(["other"], tools["scripts/misc_other.py"]["projects"])

    def test_summary_sha_size_mtime_and_no_raw_body(self) -> None:
        raw = '"""Первая строка описания.\n\nВторая строка.\n"""\nVALUE = "raw-" + "body-must-not-leak"\n'
        path = self.write("scripts/measure_strata.py", raw, mtime=1700000000)
        item = self.document()["tools"][0]

        self.assertEqual("Первая строка описания.", item["summary"])
        self.assertEqual("docstring", item["summarySource"])
        self.assertEqual(".py", item["ext"])
        self.assertEqual(len(raw.encode("utf-8")), item["bytes"])
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), item["sha256"])
        self.assertEqual("2023-11-14T22:13:20Z", item["mtime"])
        self.assertNotIn("raw-body-must-not-leak", json.dumps(item, ensure_ascii=False))
        self.assertLessEqual(len(item["summary"]), 160)

    def test_shell_summary_skips_shebang(self) -> None:
        self.write("scripts/measure.sh", "#!/usr/bin/env bash\n# Замер через shell.\necho ok\n")
        summary = self.document()["tools"][0]["summary"]
        self.assertEqual("Замер через shell.", summary)
        self.assertEqual("comment", self.document()["tools"][0]["summarySource"])

    def test_summary_source_none_has_no_filename_fallback(self) -> None:
        self.write("scripts/no_description.py", "VALUE = 1\n")
        self.write("scripts/plain.txt", "VALUE = 1\n")
        tools = {item["path"]: item for item in self.document()["tools"]}
        for path in ("scripts/no_description.py", "scripts/plain.txt"):
            self.assertEqual("", tools[path]["summary"])
            self.assertEqual("none", tools[path]["summarySource"])
        self.assertNotIn("no_description", tools["scripts/no_description.py"]["summary"])

    def test_summary_absolute_paths_are_sanitized_in_all_outputs(self) -> None:
        private_paths = (
            r"C:\Users\alice\secret",
            r"G:\Models\kat",
            "/home/alice/private",
            "E:/tmp/run.log",
            r"\\server\share\private",
        )
        url = "https://example.com/docs"
        escaped_paths = [path.replace("\\", "\\\\") for path in private_paths]
        raw = '"""' + " | ".join(escaped_paths + [url]) + '"""\nVALUE = 1\n'
        self.write("scripts/privacy_fixture.py", raw)
        outputs = self.outputs(docs_out=self.docs)
        registry_json_text = outputs[self.out / "registry.json"].decode("utf-8")
        document = json.loads(registry_json_text)
        summary = document["tools"][0]["summary"]
        registry_text = outputs[self.out / "REGISTRY.md"].decode("utf-8")
        docs_text = outputs[self.docs / "glm-registry.md"].decode("utf-8")

        for path in private_paths:
            self.assertNotIn(path, registry_json_text)
            self.assertNotIn(path, summary)
            self.assertNotIn(path, registry_text)
            self.assertNotIn(path, docs_text)
        self.assertEqual(5, summary.count("<path>"))
        self.assertIn("<path>", registry_text)
        self.assertIn("<path>", docs_text)
        self.assertIn(url, summary)
        self.assertIn(url, registry_text)
        self.assertIn(url, docs_text)

    def test_long_summary_is_truncated(self) -> None:
        self.write("scripts/docs_long.py", '"""' + "я" * 200 + '"""\nVALUE = 1\n')
        summary = self.document()["tools"][0]["summary"]
        self.assertEqual(160, len(summary))
        self.assertTrue(summary.endswith("..."))

    def test_lifecycle_uses_date_in_filename(self) -> None:
        self.write("scripts/reusable_tool.py", '"""Описание."""\n')
        self.write("scripts/probe_2026-11-28.py", '"""Описание."""\n')
        tools = {item["path"]: item for item in self.document()["tools"]}
        self.assertEqual("reusable", tools["scripts/reusable_tool.py"]["lifecycle"])
        self.assertEqual("session-specific", tools["scripts/probe_2026-11-28.py"]["lifecycle"])

    def test_exclusions_do_not_read_private_sessions_or_binary(self) -> None:
        self.write("scripts/visible.py", '"""Видимый инструмент."""\n')
        self.write("scripts/__pycache__/hidden.py", '"""Скрытый."""\n')
        self.write("scripts/_superseded/old.py", '"""Старый."""\n')
        self.write("scripts/private/secret.py", '"""Приватный."""\n')
        self.write("scripts/2026-11-28_session/raw.py", '"""Сессия."""\n')
        self.write("private/outside_scope.py", '"""Вне области."""\n')
        self.write("logs/outside_scope.py", '"""Вне области."""\n')
        self.write("scripts/blob.bin", b"binary\x00data")
        self.write("scripts/non_utf8.txt", b"\xff\xfe\x00")

        paths = [item["path"] for item in self.document()["tools"]]
        self.assertEqual(["scripts/visible.py"], paths)
        counts = self.document()["counts"]
        self.assertEqual(2, counts["excluded"]["binaryFiles"])
        self.assertGreaterEqual(counts["excluded"]["forbiddenDirs"], 3)

    def test_unreadable_file_is_excluded(self) -> None:
        visible = self.write("scripts/visible.py", '"""Видимый."""\n')
        unreadable = self.write("scripts/unreadable.py", '"""Нечитаемый."""\n')
        original = Path.read_bytes

        def guarded(path: Path) -> bytes:
            if path == unreadable:
                raise PermissionError("fixture")
            return original(path)

        with mock.patch.object(Path, "read_bytes", guarded):
            document = self.document()
        self.assertEqual(["scripts/visible.py"], [item["path"] for item in document["tools"]])
        self.assertEqual(1, document["counts"]["excluded"]["unreadableFiles"])
        self.assertTrue(visible.exists())

    def test_external_symlink_is_excluded(self) -> None:
        self.write("scripts/visible.py", '"""Видимый."""\n')
        outside = self.base / "outside.py"
        outside.write_text('"""Снаружи."""\n', encoding="utf-8")
        link = self.scripts / "outside_link.py"
        try:
            link.symlink_to(outside)
        except OSError as exc:
            self.skipTest("symlink недоступен: %s" % exc)
        paths = [item["path"] for item in self.document()["tools"]]
        self.assertEqual(["scripts/visible.py"], paths)
        self.assertEqual(1, self.document()["counts"]["excluded"]["externalSymlinks"])

    def test_deterministic_order_and_bytes(self) -> None:
        self.write("scripts/z_last.py", '"""Z."""\n', mtime=1700000000)
        self.write("scripts/a_first.py", '"""A."""\n', mtime=1700000000)
        first = self.outputs(docs_out=self.docs)
        second = self.outputs(docs_out=self.docs)
        self.assertEqual(first, second)
        tools = json.loads(first[self.out / "registry.json"].decode("utf-8"))["tools"]
        self.assertEqual(["scripts/a_first.py", "scripts/z_last.py"], [item["path"] for item in tools])

    def test_check_drift_is_read_only(self) -> None:
        source = self.write("scripts/measure.py", '"""До."""\nVALUE = 1\n')
        outputs = self.outputs()
        registry.write_outputs(outputs)
        self.assertEqual([], registry.output_drift(outputs))
        before = (self.out / "registry.json").read_bytes()

        source.write_text('"""После."""\nVALUE = 2\n', encoding="utf-8")
        changed = self.outputs()
        self.assertEqual(
            [self.out / "registry.json", self.out / "REGISTRY.md"],
            registry.output_drift(changed),
        )
        self.assertEqual(before, (self.out / "registry.json").read_bytes())

    def test_cli_check_does_not_create_outputs(self) -> None:
        self.write("scripts/measure.py", '"""Замер."""\n')
        argv = ["--root", str(self.root), "--out-dir", str(self.out), "--check"]
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stdout):
            rc = registry.main(argv)
        self.assertEqual(1, rc)
        self.assertFalse((self.out / "registry.json").exists())
        self.assertFalse((self.out / "REGISTRY.md").exists())

    def test_docs_summary_has_provenance_counts_and_top_limit(self) -> None:
        for index in range(12):
            self.write("scripts/measure_%02d.py" % index, '"""Инструмент %d."""\n' % index,
                       mtime=1700000000 + index)
        self.write("scripts/probe_2026-11-28.py", '"""Сессия."""\n', mtime=1800000000)
        outputs = self.outputs(docs_out=self.docs)
        text = outputs[self.docs / "glm-registry.md"].decode("utf-8")
        scanner_sha = registry.scanner_sha256()

        self.assertIn(self.root.resolve().as_posix(), text)
        self.assertIn(scanner_sha, text)
        self.assertIn("инструментов: **13**", text)
        self.assertIn("raw sessions/private не сканируются", text)
        self.assertIn("Category, project tags и lifecycle — эвристики навигации, не строгая типизация.", text)
        registry_text = outputs[self.out / "REGISTRY.md"].decode("utf-8")
        self.assertIn("Category, project tags и lifecycle — эвристики навигации, не строгая типизация.", registry_text)
        self.assertEqual(10, sum(line.startswith("| scripts/") for line in text.splitlines()))
        self.assertNotIn("probe_2026-11-28.py", text)

    def test_registry_json_has_no_absolute_paths_or_raw_sessions(self) -> None:
        self.write("scripts/measure.py", '"""Замер."""\nSECRET = "raw-secret"\n')
        self.write("2026-11-28_session/raw.log", "raw session secret\n")
        text = self.outputs()[self.out / "registry.json"].decode("utf-8")
        self.assertNotIn(str(self.base), text)
        self.assertNotIn("raw-secret", text)
        self.assertNotIn("raw session secret", text)
        self.assertNotIn("2026-11-28_session", text)


if __name__ == "__main__":
    unittest.main()
