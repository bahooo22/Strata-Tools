"""Запуск и остановка бэкендов по профилям: «сервер такой-то с такой-то моделью».

Профили лежат в gateway/config.json (profiles): для Страты — путь к config/strata-*.json,
для llama — exe, модель и аргументы. Один процесс за раз (32 ГБ RAM).
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[2]   # Strata-3060Ti
HARNESS = ROOT / "harness"
ENGINE = ROOT / "engine"
PY = ENGINE / ".venv" / "Scripts" / "python.exe"
CUDA_BIN = r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3\bin\x64"
LOG_DIR = HARNESS / "logs"
_HCACHE: dict[int, tuple[float, bool]] = {}


def _health(port: int, timeout: float = 0.5, cache: float = 0.0) -> bool:
    """ живо ли на порту; cache > 0 отдаёт последний ответ столько секунд.

    Кэш нужен панели: список профилей опрашивается каждые несколько секунд, и без него
    N портов, молчащих сквозь файрвол, складываются в секунды ожидания.
    """
    now = time.time()
    hit = _HCACHE.get(port)
    if cache and hit and now - hit[0] < cache:
        return hit[1]
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=timeout) as r:
            ok = r.status == 200
    except Exception:
        ok = False
    _HCACHE[port] = (now, ok)
    return ok


def _tail(path: pathlib.Path, n: int = 6) -> list[str]:
    try:
        return path.read_text(encoding="utf-8", errors="replace").splitlines()[-n:]
    except OSError:
        return []


def _atomic(path: pathlib.Path, doc: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


class Launcher:
    def __init__(self, cfg: dict, cfg_dir: pathlib.Path, cfg_file: pathlib.Path | None = None):
        self.cfg = cfg
        self.cfg_dir = pathlib.Path(cfg_dir)
        self.cfg_file = pathlib.Path(cfg_file) if cfg_file else self.cfg_dir / "config.json"
        self.proc: subprocess.Popen | None = None
        self.current: str | None = None
        self.log: pathlib.Path | None = None
        self.env: dict = {}
        self.backends = cfg.get("backends", {})

    def _engine_cfg(self, p: dict) -> pathlib.Path:
        path = pathlib.Path(p["config"])
        return path if path.is_absolute() else (self.cfg_dir / path).resolve()

    def profiles(self) -> list[dict]:
        """Короткий список для панелей: конфиги движка не читаем, детали — в detail(slug)."""
        items = list((self.cfg.get("profiles") or {}).items())
        ports = [int(p.get("port") or 0) for _, p in items]
        with ThreadPoolExecutor(max_workers=min(16, max(1, len(ports)))) as ex:
            alive = list(ex.map(lambda pt: _health(pt, 0.4, 2.0) if pt else False, ports))
        out = []
        for (slug, p), running in zip(items, alive):
            out.append({"slug": slug, "engine": p.get("engine"),
                        "model": p.get("model") or p.get("name") or slug, "name": p.get("name") or slug,
                        "port": int(p.get("port") or 0), "running": running,
                        "started_by_gateway": slug == self.current})
        return out

    def detail(self, slug: str) -> dict:
        """Профиль так, как его увидит панель: аргументы и env того файла, который читает движок."""
        p = (self.cfg.get("profiles") or {}).get(slug)
        if not p:
            raise KeyError(f"неизвестный профиль: {slug}")
        row = {"slug": slug, "engine": p.get("engine"), "port": int(p.get("port") or 0),
               "model": p.get("model") or p.get("name") or slug, "name": p.get("name") or slug,
               "env": dict(p.get("env") or {}), "args": [str(x) for x in (p.get("args") or [])],
               "file": str(self.cfg_file)}
        if p.get("engine") == "strata":
            row["file"] = str(self._engine_cfg(p))
            try:
                doc = json.loads(pathlib.Path(row["file"]).read_text(encoding="utf-8"))
                row["args"] = [str(x) for x in (doc.get("args") or [])]
                row["env"] = doc.get("env") or {}
            except (OSError, json.JSONDecodeError) as e:
                row["error"] = f"конфиг движка: {e}"
        try:
            cmd, cwd, env = self._cmd(slug, p)
            row["cmd"] = [str(c) for c in cmd]
            row["cwd"] = str(cwd)
            row["launch_env"] = env
        except (OSError, ValueError, KeyError) as e:
            row["error"] = str(e)
        return row

    def save(self, slug: str, args: list | None = None, env: dict | None = None) -> dict:
        """Правка аргументов/env профиля на диске: у Страты — в конфиге движка, у llama — в конфиге gateway."""
        p = (self.cfg.get("profiles") or {}).get(slug)
        if not p:
            raise KeyError(f"неизвестный профиль: {slug}")
        engine = p.get("engine")
        if engine == "strata":
            path = self._engine_cfg(p)
            doc = json.loads(path.read_text(encoding="utf-8"))
            if args is not None:
                doc["args"] = [str(x) for x in args]
            if env is not None:
                doc["env"] = {str(k): str(v) for k, v in env.items()}
            _atomic(path, doc)
        elif engine == "llama":
            if args is not None:
                p["args"] = [str(x) for x in args]
            if env is not None:
                p["env"] = {str(k): str(v) for k, v in env.items()}
            _atomic(self.cfg_file, self.cfg)
        else:
            raise ValueError(f"{slug}: engine должен быть strata или llama")
        return self.detail(slug)

    def _cmd(self, slug: str, p: dict) -> tuple[list[str], pathlib.Path, dict]:
        port = int(p.get("port") or 0)
        if not port:
            raise ValueError(f"{slug}: в профиле нет port")
        if p.get("engine") == "strata":
            cfg_path = self._engine_cfg(p)
            if not cfg_path.exists():
                raise FileNotFoundError(f"конфиг не найден: {cfg_path}")
            # env живёт в конфиге движка (STRATA_Q36_FA_LAYER, STRATA_Q36_SUPER_CHUNK): без него тот же профиль
            # запускается без FA/super и цифры не совпадают с bat-сеткой
            engine_env = json.loads(cfg_path.read_text(encoding="utf-8")).get("env") or {}
            return ([str(PY), str(ENGINE / "terminal" / "serve" / "server.py"), "--engine", "strata",
                     "--config", str(cfg_path), "--port", str(port)], ENGINE / "terminal", engine_env)
        if p.get("engine") == "llama":
            exe = pathlib.Path(p.get("exe") or (ROOT / "llama-master" / "build-master" / "bin" / "llama-server.exe"))
            model = pathlib.Path(p["model"])
            if not exe.exists():
                raise FileNotFoundError(f"llama-server не найден: {exe}")
            if not model.exists():
                raise FileNotFoundError(f"модель не найдена: {model}")
            cmd = [str(exe), "-m", str(model), "--host", "127.0.0.1", "--port", str(port)]
            cmd += [str(x) for x in (p.get("args") or [])]
            return cmd, ENGINE, p.get("env") or {}
        raise ValueError(f"{slug}: engine должен быть strata или llama")

    def stop(self) -> dict:
        if self.proc is None or self.proc.poll() is not None:
            self.proc = None
            self.current = None
            return {"stopped": False, "reason": "нет запущенного этим gateway процесса"}
        slug = self.current
        self.proc.terminate()
        try:
            self.proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        # text=True не ставим: вывод taskkill в OEM-странице, а он здесь не читается —
        # в текстовом режиме потоки-читатели роняют traceback в лог gateway
        subprocess.run(["taskkill", "/F", "/IM", "strata-q36.exe"], capture_output=True)
        subprocess.run(["taskkill", "/F", "/IM", "llama-server.exe"], capture_output=True)
        self.proc = None
        self.current = None
        self.env = {}
        return {"stopped": True, "slug": slug}

    def launch(self, slug: str, timeout: int = 600, env_over: dict | None = None) -> dict:
        p = (self.cfg.get("profiles") or {}).get(slug)
        if not p:
            raise KeyError(f"неизвестный профиль: {slug}")
        port = int(p.get("port") or 0)
        if _health(port):
            raise RuntimeError(f"порт {port} уже занят живым сервером; сначала /admin/api/stop")
        self.stop()
        cmd, cwd, engine_env = self._cmd(slug, p)
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        self.log = LOG_DIR / f"gateway-launch-{slug}.log"
        env = dict(**__import__("os").environ)
        env["PATH"] = CUDA_BIN + ";" + env.get("PATH", "")
        env.update({k: str(v) for k, v in engine_env.items()})
        env.update({k: str(v) for k, v in (env_over or {}).items()})
        self.env = {k: v for k, v in env.items() if k.startswith("STRATA_") or k.startswith("GGML_")}
        with self.log.open("w", encoding="utf-8", errors="replace") as fh:
            self.proc = subprocess.Popen(cmd, cwd=str(cwd), stdout=fh, stderr=subprocess.STDOUT, env=env)
        self.current = slug
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.proc.poll() is not None:
                tail = _tail(self.log)
                self.current = None
                raise RuntimeError(f"{slug}: процесс завершился; лог {self.log}: {tail}")
            if _health(port):
                return {"launched": True, "slug": slug, "port": port, "boot_s": round(time.time() - t0, 1),
                        "log": str(self.log), "env": self.env, "args": p.get("args") or []}
            time.sleep(2)
        self.stop()
        raise TimeoutError(f"{slug}: /health не поднялся за {timeout} с; лог {self.log}: {_tail(self.log)}")
