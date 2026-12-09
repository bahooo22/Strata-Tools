"""Тесты autotune.py: чистые формулы, отсутствие побочных эффектов и режимы вывода.

Ни один тест не обращается к GPU и к сети: замер VRAM/RAM подменяется, а путь записи —
на временный каталог. Запуск без сборки:

    python -m unittest discover -s glm/scripts -p "test_autotune.py" -t glm/scripts
    python glm/scripts/test_autotune.py -v

Запуск `python -m unittest glm.scripts.test_autotune` требует пакетов glm/ и glm/scripts/
(файлов __init__.py), которых в хранилище нет.
"""
from __future__ import annotations

import io
import json
import pathlib
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import autotune


class Formulas(unittest.TestCase):
    """Пять чисел из гейта 03.11.2026 и ветки, которые их окружают."""

    def test_kv_gib_q4_0_on_128k(self):
        self.assertAlmostEqual(autotune.kv_gib(131072, "q4_0"), 2.81, places=2)

    def test_kv_gib_grows_linearly_and_with_type(self):
        half = autotune.kv_gib(65536, "q4_0")
        self.assertAlmostEqual(autotune.kv_gib(131072, "q4_0"), half * 2, places=6)
        self.assertGreater(autotune.kv_gib(131072, "f16"), autotune.kv_gib(131072, "q4_0") * 3)

    def test_llama_ub_short_and_long_window(self):
        self.assertEqual(autotune.llama_ub(16384), 4096)
        self.assertEqual(autotune.llama_ub(81920), 2048)

    def test_ncmoe_for_kat_on_free_card(self):
        got = autotune.ncmoe_for(17.9, 7900, "q4_0", 81920)
        self.assertGreaterEqual(got, 26)
        self.assertLessEqual(got, 30)

    def test_ncmoe_never_leaves_the_valid_range(self):
        for free in (0, 1000, 4000, 8192):
            got = autotune.ncmoe_for(17.9, free, "q4_0", 81920)
            self.assertGreaterEqual(got, 0)
            self.assertLessEqual(got, 40)

    def test_strata_chunk_by_free_vram(self):
        self.assertEqual(autotune.strata_chunk(81920, 3000), 512)
        self.assertEqual(autotune.strata_chunk(81920, 6000), 1024)

    def test_strata_reserve_q5_and_q4(self):
        self.assertEqual(autotune.strata_reserve(24, 81920, 3000), 1200)
        self.assertEqual(autotune.strata_reserve(17.9, 81920, 6000), 768)
        self.assertEqual(autotune.strata_reserve(17.9, 98304, 6000), 1024)


class Purity(unittest.TestCase):
    """Чистые функции ничего не пишут и не печатают."""

    def test_recommend_is_a_plain_dict_without_side_effects(self):
        before = list(pathlib.Path(tempfile.gettempdir()).glob("autotune-test-*"))
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            rec = autotune.recommend("llama", 81920, 17.9, "q4_0", 7900, 24576, 8)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(err.getvalue(), "")
        self.assertEqual(sorted(rec)[:3], ["cores", "ctx", "engine"])
        self.assertEqual(rec["ub"], 2048)
        self.assertEqual(list(pathlib.Path(tempfile.gettempdir()).glob("autotune-test-*")), before)

    def test_strata_branch_keys(self):
        rec = autotune.recommend("strata", 81920, 17.9, "q4_0", 7900, 24576, 8)
        self.assertEqual(rec["mtp"], 0)
        self.assertIn("chunk", rec)
        self.assertIn("reserve_mib", rec)
        self.assertNotIn("ub", rec)


class Cli(unittest.TestCase):
    """Режимы вывода: текст, --json, --check (без записи), --write (пишет)."""

    def run_cli(self, argv, root=None, vram=(0, 8192)):
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "argv", ["autotune.py"] + argv), \
             mock.patch.object(autotune, "vram_mib", return_value=vram), \
             mock.patch.object(autotune, "ram_mib", return_value=24576), \
             mock.patch.object(autotune, "ROOT", root or autotune.ROOT), \
             redirect_stdout(stdout), redirect_stderr(stderr):
            rc = autotune.main()
        return rc, stdout.getvalue(), stderr.getvalue()

    def test_default_text_output_keeps_the_old_shape(self):
        rc, out, _ = self.run_cli(["--engine", "llama", "--ctx", "81920", "--model-gib", "17.9", "--kv", "q4_0"])
        self.assertEqual(rc, 0)
        line = out.strip().splitlines()[0]
        self.assertTrue(line.startswith("engine=llama ctx=81920 kv=q4_0"), line)
        self.assertIn(" kv_gib=1.76", line)
        self.assertIn(" ub=2048", line)
        self.assertNotIn("written:", out)

    def test_json_parses_and_matches_the_text_mode(self):
        rc, out, _ = self.run_cli(["--engine", "strata", "--ctx", "81920", "--json"])
        self.assertEqual(rc, 0)
        rec = json.loads(out.strip())
        self.assertEqual(rec["engine"], "strata")
        self.assertEqual(rec["chunk"], 1024)
        self.assertEqual(rec["reserve_mib"], 768)
        rc2, out2, _ = self.run_cli(["--engine", "strata", "--ctx", "81920"])
        for key in ("chunk", "reserve_mib", "mtp"):
            self.assertIn(f"{key}={rec[key]}", out2.strip())

    def test_check_does_not_write_even_with_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            rc, out, err = self.run_cli(["--engine", "llama", "--ctx", "16384", "--write", "--check"], root=root)
            self.assertEqual(rc, 0)
            self.assertIn("файл не записан", err)
            self.assertIn("engine=llama", out)
            self.assertEqual(list(root.glob("**/autotune-*.md")), [])

    def test_write_creates_the_report_under_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "engine-root"
            (root / "harness" / "reports").mkdir(parents=True)
            rc, out, _ = self.run_cli(["--engine", "strata", "--ctx", "81920", "--write"], root=root)
            self.assertEqual(rc, 0)
            written = list((root / "harness" / "reports").glob("autotune-*.md"))
            self.assertEqual(len(written), 1)
            self.assertIn("written:", out)
            body = written[0].read_text(encoding="utf-8")
            self.assertIn("- chunk: 1024", body)
            self.assertIn("- reserve_mib: 768", body)

    def test_json_mode_is_silent_about_a_busy_gpu(self):
        rc, out, err = self.run_cli(["--engine", "llama", "--ctx", "16384", "--json"], vram=(6000, 8192))
        self.assertEqual(rc, 0)
        self.assertEqual(err.strip(), "")
        self.assertEqual(json.loads(out.strip())["free_vram_mib"], 2192)

    def test_text_mode_still_warns_about_a_busy_gpu(self):
        rc, out, err = self.run_cli(["--engine", "llama", "--ctx", "16384"], vram=(6000, 8192))
        self.assertEqual(rc, 0)
        self.assertIn("GPU занят", err)
        self.assertIn("free_vram_mib=2192", out)

    def test_free_gpu_does_not_warn(self):
        rc, out, err = self.run_cli(["--engine", "llama", "--ctx", "16384"], vram=(300, 8192))
        self.assertEqual(rc, 0)
        self.assertEqual(err.strip(), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
