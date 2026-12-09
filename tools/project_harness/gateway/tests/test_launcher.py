"""Тесты launcher: профили, команды, отказ на занятом порту, остановка без процесса."""
from __future__ import annotations

import json
import pathlib
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import launcher  # noqa: E402


def cfg() -> dict:
    return {
        "profiles": {
            "strata-test": {"engine": "strata", "config": "../config/strata-kat-iq4xs.json", "port": 8199},
            "llama-test": {"engine": "llama", "port": 8198, "model": str(launcher.ROOT / "README.md"),
                           "args": ["-c", "1024"]},
            "broken": {"engine": "other", "port": 8197},
        }
    }


class LauncherTest(unittest.TestCase):
    def test_profiles_list(self) -> None:
        lc = launcher.Launcher(cfg(), launcher.HARNESS / "gateway")
        rows = {p["slug"]: p for p in lc.profiles()}
        self.assertEqual(set(rows), {"strata-test", "llama-test", "broken"})
        self.assertFalse(rows["strata-test"]["running"])

    def test_strata_command_uses_absolute_config(self) -> None:
        lc = launcher.Launcher(cfg(), launcher.HARNESS / "gateway")
        cmd, cwd, env = lc._cmd("strata-test", cfg()["profiles"]["strata-test"])
        self.assertIn(str(launcher.ENGINE / "terminal" / "serve" / "server.py"), cmd)
        self.assertIn("--config", cmd)
        cfg_path = pathlib.Path(cmd[cmd.index("--config") + 1])
        self.assertTrue(cfg_path.is_absolute())
        self.assertTrue(cfg_path.exists())
        self.assertEqual(cwd, launcher.ENGINE / "terminal")
        # env берётся из конфига движка: без него тот же профиль стартует без FA/super
        self.assertEqual(env, json.loads(cfg_path.read_text(encoding="utf-8")).get("env") or {})

    def test_unknown_engine_and_slug(self) -> None:
        lc = launcher.Launcher(cfg(), launcher.HARNESS / "gateway")
        with self.assertRaises(ValueError):
            lc._cmd("broken", cfg()["profiles"]["broken"])
        with self.assertRaises(KeyError):
            lc.launch("nope")

    def test_stop_without_process(self) -> None:
        lc = launcher.Launcher(cfg(), launcher.HARNESS / "gateway")
        self.assertEqual(lc.stop()["stopped"], False)

    def test_launch_refuses_busy_port(self) -> None:
        class Ok(BaseHTTPRequestHandler):
            def log_message(self, *a) -> None:
                pass

            def do_GET(self) -> None:
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"ok")

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Ok)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            lc = launcher.Launcher(cfg(), launcher.HARNESS / "gateway")
            p = dict(cfg()["profiles"]["llama-test"], port=port)
            lc.cfg["profiles"]["llama-test"] = p
            with self.assertRaises(RuntimeError):
                lc.launch("llama-test", timeout=5)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
