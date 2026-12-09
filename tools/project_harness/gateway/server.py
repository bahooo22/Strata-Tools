"""Gateway: один вход для llama.cpp и Strata, память в SQLite, сжатие по порогу.

    клиент → 127.0.0.1:8080 (этот сервер) → llama-server :8081 / Strata serve :8082

Клиенту не нужен conversation_id: gateway сам сопоставляет присланный messages[]
с лентой в БД по хэшу префикса и подменяет сжатую часть сводкой.
"""
from __future__ import annotations

import argparse
import http.client
import json
import pathlib
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import boundary as bnd  # noqa: E402
import checkpoint  # noqa: E402
import compact  # noqa: E402
import headroom_hook
import launcher  # noqa: E402
import metrics
import pressure  # noqa: E402
import record  # noqa: E402
import store  # noqa: E402
import writer  # noqa: E402

CFG: dict = {}
LAUNCHER = None
DB = None
DB_LOCK = threading.Lock()
CONN = None


def load_cfg(path: pathlib.Path) -> dict:
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg["_dir"] = str(path.parent)
    for key in ("db", "memory_dir"):
        if cfg.get(key):
            p = pathlib.Path(cfg[key])
            if not p.is_absolute():
                cfg[key] = str((path.parent / p).resolve())
    for name, b in cfg.get("backends", {}).items():
        b.setdefault("model", name)
        b.setdefault("n_ctx", 32768)
    return cfg


def conn():
    global CONN
    if CONN is None:
        db = CFG.get("db") or str(HERE / "data" / "sessions.db")
        if not pathlib.Path(db).is_absolute():
            db = str((HERE / db).resolve())
        CONN = store.connect(db)
    return CONN


def backend_for(model: str) -> tuple[str, dict, str]:
    backends = CFG.get("backends", {})
    for name in backends:
        if model.endswith(f"-{name}"):
            return name, backends[name], model[: -(len(name) + 1)]
    for name, b in backends.items():
        if b.get("model") == model:
            return name, b, model
    name = CFG.get("default_backend") or next(iter(backends))
    return name, backends[name], backends[name].get("model", model)


def http_json(method: str, url: str, body: dict | None = None, timeout: int = 600) -> tuple[int, dict | bytes]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data else {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            try:
                return r.status, json.loads(raw)
            except json.JSONDecodeError:
                return r.status, raw
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except (urllib.error.URLError, OSError) as e:
        return 0, {"error": f"backend unreachable: {e}"}


def models_list() -> list[dict]:
    out: list[dict] = []
    for name, b in CFG.get("backends", {}).items():
        status, data = http_json("GET", b["url"].rstrip("/") + "/v1/models", timeout=3)
        ids: list[str] = []
        if status == 200 and isinstance(data, dict):
            ids = [m.get("id") for m in data.get("data", []) if m.get("id")]
        if not ids:
            ids = [b.get("model", name)]
        for mid in ids:
            out.append({"id": f"{mid}-{name}", "object": "model", "owned_by": name})
    return out


def after_turn(session: int, backend_name: str, backend: dict) -> None:
    """Чекпойнты на 20/45/70 % и граница пересборки на пороге — тем же кодом, что и ручная кнопка."""
    memory_dir = pathlib.Path(CFG.get("memory_dir") or (HERE / "data" / "memory"))
    if not memory_dir.is_absolute():
        memory_dir = HERE / memory_dir
    try:
        with DB_LOCK:
            crossed = pressure.crossed(conn(), session, [int(t) for t in CFG.get("checkpoint_at", [20, 45, 70])])
            for t in crossed:
                cp = checkpoint.build(conn(), session)
                checkpoint.write_checkpoint(memory_dir, cp)
                checkpoint.write_memory(memory_dir, cp)
                pressure.mark(conn(), session, t)
    except Exception as e:  # noqa: BLE001 - чекпойнт не должен ломать ответ
        print(f"[gateway] чекпойнт не записан: {e}", file=sys.stderr)
    maybe_auto_compact(session, backend_name, backend)


def maybe_auto_compact(session: int, backend_name: str, backend: dict) -> None:
    spec = str(CFG.get("compact_boundary_at", "85"))
    fill = pressure.fill_ratio(conn(), session)
    if not pressure.should_compact(fill, spec):
        return
    prompt = HERE / "prompts" / "summarize.txt"
    try:
        compact.compact(conn(), session, None, "mixed", backend["url"], backend["model"], prompt)
    except Exception as e:  # noqa: BLE001 - сжатие не должно ломать ответ клиенту
        print(f"[gateway] авто-сжатие не удалось: {e}", file=sys.stderr)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args) -> None:
        print(f"[gateway] {self.address_string()} {fmt % args}", file=sys.stderr)

    # ---- helpers
    def send_json(self, status: int, data: dict | list) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def send_file(self, path: pathlib.Path, ctype: str = "text/html; charset=utf-8") -> None:
        raw = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def body_json(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def send_static(self, rel: str) -> None:
        """Раздаёт файлы web/ только внутри самого web/: путь проверяется уже разрешенным, иначе ../
        вывело бы наружу через любые разделители, которые принимает Windows."""
        web = (HERE / "web").resolve()
        target = (web / rel).resolve()
        if not target.is_relative_to(web) or not target.is_file():
            return self.send_json(404, {"error": f"no such file under web/: {rel}"})
        ctype = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
                 ".json": "application/json; charset=utf-8", ".svg": "image/svg+xml",
                 ".woff2": "font/woff2"}.get(target.suffix.lower(), "text/html; charset=utf-8")
        return self.send_file(target, ctype)

    # ---- GET
    def do_GET(self) -> None:
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            return self.send_file(HERE / "web" / "index.html")
        if path == "/admin":
            return self.send_file(HERE / "web" / "admin.html")
        if path.startswith("/web/"):
            return self.send_static(path[len("/web/"):])
        if path == "/health":
            return self.send_json(200, {"status": "ok", "service": "gateway", "backends": list(CFG.get("backends", {}))})
        if path == "/v1/models":
            return self.send_json(200, {"object": "list", "data": models_list()})
        if path == "/v1/history":
            sid = self._session_arg()
            if sid is None:
                return self.send_json(400, {"error": "session required"})
            with DB_LOCK:
                rows = store.all_messages(conn(), sid)
            return self.send_json(200, {"session": sid, "messages": [
                {"seq": r["seq"], "role": r["role"], "created": r["created"], "content": r["content"],
                 "reasoning_content": r["reasoning"] or None, "stopped": r["kind"] == "stopped"}
                for r in rows]})
        if path == "/admin/api/metrics":
            return self.send_json(200, metrics.sample())
        if path == "/stats":
            sid = self._session_arg()
            if sid is None:
                return self.send_json(400, {"error": "session required"})
            with DB_LOCK:
                return self.send_json(200, store.stats(conn(), sid))
        if path == "/admin/api/models":
            return self.send_json(200, {"profiles": LAUNCHER.profiles() if LAUNCHER else []})
        if path == "/admin/api/profile":
            if not LAUNCHER:
                return self.send_json(503, {"error": "launcher not configured"})
            slug = self._query_arg("slug")
            if not slug:
                return self.send_json(400, {"error": "slug required"})
            try:
                return self.send_json(200, LAUNCHER.detail(slug))
            except KeyError as e:
                return self.send_json(404, {"error": str(e)})
        if path == "/admin/api/state":
            with DB_LOCK:
                rows = conn().execute(
                    "SELECT s.id, s.title, s.created, (SELECT MAX(seq) FROM message WHERE session=s.id) AS last_seq "
                    "FROM session s ORDER BY s.id DESC LIMIT 50").fetchall()
                bounds = conn().execute("SELECT id, session, upto_seq, mode, created FROM boundary ORDER BY id DESC").fetchall()
            return self.send_json(200, {"sessions": [dict(r) for r in rows], "boundaries": [dict(r) for r in bounds]})
        if path == "/v1/sessions":
            with DB_LOCK:
                rows = conn().execute(
                    "SELECT s.id, s.title, (SELECT COUNT(*) FROM message WHERE session=s.id) AS messages "
                    "FROM session s ORDER BY s.id DESC LIMIT 50").fetchall()
            return self.send_json(200, {"data": [dict(r) for r in rows]})
        return self.send_json(404, {"error": "not found"})

    def _query_arg(self, name: str) -> str | None:
        q = urllib.parse.urlsplit(self.path).query
        vals = urllib.parse.parse_qs(q).get(name)
        return vals[0] if vals else None

    def _session_arg(self) -> int | None:
        sid = self._query_arg("session")
        return int(sid) if sid and sid.isdigit() else None

    # ---- POST
    def do_POST(self) -> None:
        path = self.path.split("?")[0]
        try:
            if path == "/v1/chat/completions":
                return self.chat()
            if path == "/compact":
                return self.compact_api()
            if path == "/admin/api/compact":
                return self.compact_api()
            if path == "/admin/api/launch":
                body = self.body_json()
                try:
                    return self.send_json(200, LAUNCHER.launch(body["slug"], int(body.get("timeout") or 600),
                                                               body.get("env") or None))
                except Exception as e:  # noqa: BLE001 - клиенту нужен внятный ответ
                    return self.send_json(500, {"error": str(e)})
            if path == "/admin/api/stop":
                return self.send_json(200, LAUNCHER.stop() if LAUNCHER else {"stopped": False})
            if path == "/admin/api/rollback":
                body = self.body_json()
                with DB_LOCK:
                    ok = store.rollback_boundary(conn(), int(body["boundary_id"]))
                    conn().commit()
                return self.send_json(200 if ok else 404, {"rolled_back": ok})
            if path == "/admin/api/checkpoint":
                body = self.body_json()
                name, b, _ = backend_for(body.get("model", ""))
                with DB_LOCK:
                    res = writer.run(conn(), int(body["session"]), body.get("upto_seq"), b["url"], b["model"],
                                     pathlib.Path(CFG.get("memory_dir", HERE / "data" / "memory")))
                return self.send_json(200, res)
        except Exception as e:  # noqa: BLE001 - клиенту нужен внятный ответ, а не стек
            return self.send_json(500, {"error": str(e)})
        return self.send_json(404, {"error": "not found"})

    def do_PUT(self) -> None:
        """Правка профиля: панель пишет те же поля, что и bat-сетка, а не отдельную версию истины."""
        if self.path.split("?")[0] != "/admin/api/profile":
            return self.send_json(404, {"error": "not found"})
        if not LAUNCHER:
            return self.send_json(503, {"error": "launcher not configured"})
        body = self.body_json()
        args, env = body.get("args"), body.get("env")
        if args is not None and (not isinstance(args, list)
                                 or not all(isinstance(x, (str, int, float)) for x in args)):
            return self.send_json(400, {"error": "args должен списком строк/чисел"})
        if env is not None and (not isinstance(env, dict)
                                or not all(isinstance(k, str) and isinstance(v, (str, int, float))
                                           for k, v in env.items())):
            return self.send_json(400, {"error": "env должен словарём имён в значения"})
        try:
            return self.send_json(200, LAUNCHER.save(str(body["slug"]), args, env))
        except KeyError as e:
            return self.send_json(404, {"error": str(e)})
        except Exception as e:  # noqa: BLE001 - запись конфига может упасть на правах или битом JSON
            return self.send_json(500, {"error": str(e)})

    def chat(self) -> None:
        body = self.body_json()
        model = body.get("model", "")
        name, backend, model_id = backend_for(model)
        messages = body.get("messages") or []
        system = "\n".join(m.get("content", "") for m in messages if m.get("role") == "system")
        n_ctx = int(backend.get("n_ctx") or 0)

        with DB_LOCK:
            session, new = record.ingest(conn(), messages)
            window = bnd.build_window(conn(), session, system, new, n_ctx or 32768)

        payload = dict(body)
        payload["model"] = model_id
        payload["messages"] = window
        if CFG.get("headroom"):
            payload["messages"] = headroom_hook.compress_messages(payload["messages"])
        if body.get("stream"):
            return self.chat_stream(payload, backend, name, session, n_ctx)

        status, data = http_json("POST", backend["url"].rstrip("/") + "/v1/chat/completions", payload)
        if status != 200 or not isinstance(data, dict):
            with DB_LOCK:
                record.record_failure(conn(), session, str(data)[:500])
                conn().commit()
            return self.send_json(502, {"error": "backend failed", "detail": str(data)[:1000], "session": session})

        msg = (data.get("choices") or [{}])[0].get("message") or {}
        # reasoning-модель при маленьком max_tokens успевает выдать только размышление: content
        # приходит null. Без reasoning_content в ленте оставался бы пустой ответ без мыслей.
        text = msg.get("content") or ""
        think = msg.get("reasoning_content") or ""
        usage = data.get("usage") or {}
        with DB_LOCK:
            record.record_answer(conn(), session, text, usage, n_ctx, reasoning=think)
            conn().commit()
        threading.Thread(target=after_turn, args=(session, name, backend), daemon=True).start()

        data["gateway_session"] = session
        data["gateway_backend"] = name
        self.send_json(200, data)

    def chat_stream(self, payload: dict, backend: dict, name: str, session: int, n_ctx: int) -> None:
        """Прозрачный SSE: чанки идут клиенту сразу, текст и usage копятся для БД."""
        payload = dict(payload)
        payload["stream"] = True
        payload.setdefault("stream_options", {"include_usage": True})
        url = backend["url"].rstrip("/") + "/v1/chat/completions"
        req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            upstream = urllib.request.urlopen(req, timeout=600)
        except urllib.error.HTTPError as e:
            with DB_LOCK:
                record.record_failure(conn(), session, str(e.read())[:500])
                conn().commit()
            return self.send_json(502, {"error": "backend failed", "session": session})
        except (urllib.error.URLError, OSError) as e:
            with DB_LOCK:
                record.record_failure(conn(), session, f"backend unreachable: {e}")
                conn().commit()
            return self.send_json(502, {"error": f"backend unreachable: {e}", "session": session})

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()

        first = json.dumps({"gateway_session": session, "gateway_backend": name}).encode()
        line = b"data: " + first + b"\n\n"
        self.wfile.write(b"%x\r\n" % len(line) + line + b"\r\n")
        self.wfile.flush()

        parts: list[str] = []
        thinks: list[str] = []
        usage: dict = {}
        saw_done = False
        try:
            for raw in upstream:
                self.wfile.write(b"%x\r\n" % len(raw) + raw + b"\r\n")
                self.wfile.flush()
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                chunk = line[5:].strip()
                if chunk == "[DONE]":
                    saw_done = True
                    continue
                try:
                    obj = json.loads(chunk)
                except json.JSONDecodeError:
                    continue
                if obj.get("usage"):
                    usage = obj["usage"]
                delta = ((obj.get("choices") or [{}])[0].get("delta") or {})
                if delta.get("content"):
                    parts.append(delta["content"])
                if delta.get("reasoning_content"):
                    thinks.append(delta["reasoning_content"])
        except (OSError, http.client.HTTPException):
            # Бэкенд умирает на полуслове, клиент закрывает соединение посреди генерации:
            # накопленное ниже всё равно уходит в ленту, а не выбрасывается.
            pass
        finally:
            upstream.close()

        # Пометка описывает генерацию, а не транспорт: штатный конец SSE — служебный кадр
        # [DONE], который обязаны слать оба движка. Построчное чтение обрыв от нормального
        # конца не отличает (закрытый без терминатора chunked-поток даёт чистый EOF без
        # исключения — проверено на живом бэкенде), а уход клиента, уже получившего полный
        # ответ, не делает этот ответ остановленным.
        stopped = not saw_done

        text = "".join(parts)
        try:
            if stopped:
                note = json.dumps({"gateway_stopped": True}).encode()
                line = b"data: " + note + b"\n\n"
                self.wfile.write(b"%x\r\n" % len(line) + line + b"\r\n")
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
        except OSError:
            pass  # клиент ушёл: ленту это касаться не может, пометка уже выведена из [DONE]

        if text or thinks:
            with DB_LOCK:
                record.record_answer(conn(), session, text, usage, n_ctx,
                                     reasoning="".join(thinks), stopped=stopped)
                conn().commit()
        elif stopped:
            # иначе реплика пользователя остаётся сиротой: лента обязана объяснить, почему ответа нет
            with DB_LOCK:
                record.record_failure(conn(), session, "stream cut before the first token")
                conn().commit()
        threading.Thread(target=after_turn, args=(session, name, backend), daemon=True).start()

    def compact_api(self) -> None:
        body = self.body_json()
        session = int(body["session"])
        mode = body.get("mode", "mixed")
        name, backend, _ = backend_for(body.get("model", ""))
        prompt = HERE / "prompts" / "summarize.txt"
        with DB_LOCK:
            res = compact.compact(conn(), session, body.get("upto_seq"), mode, backend["url"], backend["model"], prompt)
        self.send_json(200, res)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(HERE / "config.json"))
    ap.add_argument("--port", type=int, default=None)
    a = ap.parse_args()
    global CFG, LAUNCHER
    CFG = load_cfg(pathlib.Path(a.config))
    # cfg_dir — каталог gateway, а не каталог конфига: относительные пути профилей («../config/strata-*.json»)
    # написаны именно от него, и тестовый конфиг в другом месте должен видеть те же файлы
    LAUNCHER = launcher.Launcher(CFG, HERE, cfg_file=pathlib.Path(a.config).resolve())
    port = a.port or int(CFG.get("port", 8080))
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"gateway on http://127.0.0.1:{port}  backends={list(CFG.get('backends', {}))}", flush=True)
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
