"""E2E: настоящий gateway-сервер и настоящий HTTP-бэкенд (фейковый) на петле."""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import server  # noqa: E402


class Backend(BaseHTTPRequestHandler):
    last_messages: list[dict] = []
    # HTTP/1.1, а не дефолтный 1.0: только тогда chunked-обрамление читается так же,
    # как у живых llama-server/Strata, и концы потока воспроизводятся настоящими
    protocol_version = "HTTP/1.1"

    def log_message(self, *a) -> None:
        pass

    def _send(self, obj: dict) -> None:
        raw = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        if self.path == "/v1/models":
            return self._send({"data": [{"id": "fake-model"}]})
        self._send({})

    def do_POST(self) -> None:
        self.close_connection = True  # каждый ответ завершаем соединением: иначе CUT не закроет поток
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        prompt = ((body.get("messages") or [{}])[-1].get("content") or "")
        type(self).last_messages = body.get("messages") or []
        if body.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            frames = ['data: {"choices":[{"delta":{"content":"привет"}}]}\n\n',
                      'data: {"choices":[{"delta":{"content":", мир"}}]}\n\n']
            if "THINK" in prompt:
                # reasoning-модель: сначала кадры только с размышлением, потом текст
                frames = ['data: {"choices":[{"delta":{"reasoning_content":"думаю"}}]}\n\n'] + frames
            if "ABORT" in prompt:
                frames = [f'data: {{"choices":[{{"delta":{{"content":"слог {i}"}}}}]}}\n\n' for i in range(6)]
            if "CUT0" in prompt:
                frames = []  # бэкенд умер до первого токена
            slow = "ABORT" in prompt
            for chunk in frames:
                if slow:
                    # пауза между чанами: клиент успевает закрыть соединение, и обрыв
                    # (Esc в браузере) воспроизводится в тесте так же, как в жизни
                    time.sleep(0.3)
                raw = chunk.encode()
                self.wfile.write(b"%x\r\n" % len(raw) + raw + b"\r\n")
                if slow:
                    self.wfile.flush()
            if "CUT" not in prompt:
                # штатный конец SSE; в CUT его нет — сокет закрывается на полуслове,
                # как если бы бэкенд умер посреди генерации
                done = b"data: [DONE]\n\n"
                self.wfile.write(b"%x\r\n" % len(done) + done + b"\r\n")
                if "ENDCLOSE" in prompt:
                    # сервер закрыл соединение сразу после [DONE], пообещав кадр побольше:
                    # чтение у фасада бросает IncompleteRead, хотя генерация уже завершилась
                    self.wfile.write(b"9\r\nabc")
                    return
                self.wfile.write(b"0\r\n\r\n")
            return
        if "REASON" in prompt:
            # reasoning-модель успевает выдать только размышление: content приходит null
            self._send({"choices": [{"message": {"content": None, "reasoning_content": "2+2=4"}}],
                        "usage": {"prompt_tokens": 10, "completion_tokens": 3}})
            return
        self._send({"choices": [{"message": {"content": "ответ модели"}}],
                    "usage": {"prompt_tokens": 900, "completion_tokens": 7}})


def post(url: str, body: dict) -> tuple[int, dict]:
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status, json.load(r)


def get(url: str) -> tuple[int, dict]:
    with urllib.request.urlopen(url, timeout=20) as r:
        return r.status, json.load(r)


def stream_post(base: str, msgs: list[dict]) -> tuple[int, urllib.request]:
    """Открывает SSE и отдаёт ответ: первый кадр всегда содержит gateway_session."""
    req = urllib.request.Request(base + "/v1/chat/completions",
                                 data=json.dumps({"model": "fake-model-fake", "messages": msgs,
                                                  "stream": True}).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    r = urllib.request.urlopen(req, timeout=20)
    session = json.loads(r.readline().decode().strip()[5:])["gateway_session"]
    return session, r


def history_row(base: str, session: int) -> dict:
    """Лента дописывается уже после отправки клиенту: ждём, пока появится ответ модели."""
    return wait_row(base, session, "assistant")


def wait_row(base: str, session: int, role: str, timeout: float = 10.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        _, data = get(f"{base}/v1/history?session={session}")
        rows = [m for m in data["messages"] if m["role"] == role]
        if rows:
            return rows[-1]
        time.sleep(0.05)
    raise AssertionError(f"запись role={role} так и не появилась в ленте")


def tape_roles(base: str, session: int) -> list[str]:
    _, data = get(f"{base}/v1/history?session={session}")
    return [m["role"] for m in data["messages"]]


class ServerE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.backend = ThreadingHTTPServer(("127.0.0.1", 0), Backend)
        threading.Thread(target=cls.backend.serve_forever, daemon=True).start()
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = pathlib.Path(cls.tmp.name)
        server.CFG = {
            "port": 0,
            "db": str(tmp / "s.db"),
            "memory_dir": str(tmp / "memory"),
            "compact_boundary_at": "85",
            "checkpoint_at": [99],
            "headroom": False,
            "default_backend": "fake",
            "backends": {"fake": {"url": f"http://127.0.0.1:{cls.backend.server_address[1]}",
                                  "model": "fake-model", "n_ctx": 4096}},
        }
        server.CONN = None
        cls.gw = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=cls.gw.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.gw.server_address[1]}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.gw.shutdown()
        cls.backend.shutdown()
        if server.CONN is not None:
            server.CONN.close()
            server.CONN = None
        cls.tmp.cleanup()

    def test_1_models_merge(self) -> None:
        status, data = get(self.base + "/v1/models")
        self.assertEqual(status, 200)
        ids = [m["id"] for m in data["data"]]
        self.assertIn("fake-model-fake", ids)

    def test_2_chat_records_turn_and_stats(self) -> None:
        msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "вопрос"}]
        status, data = post(self.base + "/v1/chat/completions", {"model": "fake-model-fake", "messages": msgs})
        self.assertEqual(status, 200)
        self.assertEqual(data["choices"][0]["message"]["content"], "ответ модели")
        session = data["gateway_session"]
        status, stats = get(self.base + f"/stats?session={session}")
        self.assertEqual(status, 200)
        self.assertEqual(stats["turns"], 1)
        self.assertAlmostEqual(stats["last_fill"], 900 / 4096, places=3)

    def test_3_repeat_history_does_not_duplicate(self) -> None:
        msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "один"}]
        _, first = post(self.base + "/v1/chat/completions", {"model": "fake-model-fake", "messages": msgs})
        session = first["gateway_session"]
        conn = server.conn()
        before = conn.execute("SELECT COUNT(*) FROM message WHERE session=?", (session,)).fetchone()[0]
        post(self.base + "/v1/chat/completions", {"model": "fake-model-fake", "messages": msgs})
        after = conn.execute("SELECT COUNT(*) FROM message WHERE session=?", (session,)).fetchone()[0]
        self.assertEqual(after - before, 1, "повтор истории не должен удваивать ленту; вырос только ответ")
        self.assertTrue(Backend.last_messages, "повторный запрос не должен отправлять пустое окно")
        self.assertEqual([m for m in Backend.last_messages if m["role"] != "system"][0]["content"], "один")

    def test_4_compact_from_http(self) -> None:
        msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "сожми меня"}]
        _, data = post(self.base + "/v1/chat/completions", {"model": "fake-model-fake", "messages": msgs})
        session = data["gateway_session"]
        status, res = post(self.base + "/admin/api/compact",
                           {"session": session, "mode": "deterministic", "model": "fake-model-fake"})
        self.assertEqual(status, 200)
        self.assertIn("boundary", res)
        status, stats = get(self.base + f"/stats?session={session}")
        self.assertEqual(stats["boundaries"], 1)
        status, rollback = post(self.base + "/admin/api/rollback", {"boundary_id": res["boundary"]})
        self.assertEqual((status, rollback["rolled_back"]), (200, True))

    def test_5_stream_passes_sse_and_session(self) -> None:
        msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "стрим"}]
        req = urllib.request.Request(self.base + "/v1/chat/completions",
                                     data=json.dumps({"model": "fake-model-fake", "messages": msgs,
                                                      "stream": True}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read().decode()
        self.assertIn("gateway_session", raw)
        self.assertIn("привет", raw)
        self.assertIn(", мир", raw)

    def test_6_unreachable_backend_is_reported_not_swallowed(self) -> None:
        server.CFG["backends"]["dead"] = {"url": "http://127.0.0.1:1", "model": "dead-model", "n_ctx": 4096}
        try:
            status, data = get(self.base + "/v1/models")
            self.assertEqual(status, 200, "недоступный бэкенд не должен ломать список моделей")
            self.assertIn("dead-model-dead", [m["id"] for m in data["data"]])
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                post(self.base + "/v1/chat/completions",
                     {"model": "dead-model-dead", "messages": [{"role": "user", "content": "x"}]})
            self.assertEqual(ctx.exception.code, 502)
        finally:
            server.CFG["backends"].pop("dead", None)

    def test_7_reasoning_only_answer_is_kept(self) -> None:
        msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "REASON 2+2"}]
        status, data = post(self.base + "/v1/chat/completions", {"model": "fake-model-fake", "messages": msgs})
        self.assertEqual(status, 200, "ответ без текста не должен ронять шлюз")
        row = history_row(self.base, data["gateway_session"])
        self.assertEqual(row["reasoning_content"], "2+2=4", "размышление — часть ответа, его нельзя терять")
        self.assertEqual(row["content"], "", "пустой текст ленты — пустая строка, а не NULL")

    def test_8_stream_persists_reasoning(self) -> None:
        msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "THINK стрим"}]
        session, r = stream_post(self.base, msgs)
        while r.readline():
            pass
        r.close()
        row = history_row(self.base, session)
        self.assertEqual(row["content"], "привет, мир")
        self.assertEqual(row["reasoning_content"], "думаю", "кадры reasoning_content должны накопиться в ленте")
        self.assertFalse(row["stopped"])

    def test_9_cut_upstream_keeps_partial_answer(self) -> None:
        """Бэкенд закрыл поток без терминатора (умер посреди генерации) — накопленное не теряется."""
        msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "CUT оборви поток"}]
        session, r = stream_post(self.base, msgs)
        while r.readline():
            pass
        r.close()
        row = history_row(self.base, session)
        self.assertTrue(row["content"], "куски, дошедшие до обрыва, должны остаться в ленте")
        self.assertTrue(row["stopped"], "оборванный ответ помечается, а не выдаётся за полный")

    def test_10_client_abort_keeps_partial_answer(self) -> None:
        """Esc в браузере: клиент закрывает соединение посреди генерации — сиротской реплики не остаётся."""
        msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "ABORT медленно"}]
        session, r = stream_post(self.base, msgs)
        r.readline()  # первый кусок ушёл клиенту
        r.close()     # обрыв, как по кнопке «Остановить»
        row = history_row(self.base, session)
        self.assertTrue(row["content"], "оборванный клиентом ответ не должен исчезать из ленты")

    def test_11_empty_cut_leaves_no_orphan(self) -> None:
        """Бэкенд оборвался до первого токена: лента получает запись о сбое, а не пустоту."""
        msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "CUT0 пусто"}]
        session, r = stream_post(self.base, msgs)
        while r.readline():
            pass
        r.close()
        row = wait_row(self.base, session, "tool", timeout=2.0)
        self.assertIn("stream cut", row["content"])
        self.assertNotIn("assistant", tape_roles(self.base, session),
                         "пустой оборванный стрим не должен притворяться ответом")


    def test_12_end_close_after_done_is_not_a_cut(self) -> None:
        """Бэкенд закрыл соединение сразу за [DONE], оборвав кадр: исключение — не остановка."""
        msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "ENDCLOSE штатный конец"}]
        session, r = stream_post(self.base, msgs)
        while r.readline():
            pass
        r.close()
        row = history_row(self.base, session)
        self.assertEqual(row["content"], "привет, мир")
        self.assertFalse(row["stopped"], "конец после [DONE] не обрыв: пометка была бы ложью")

    def test_13_client_leaving_after_done_keeps_full_answer(self) -> None:
        """Клиент закрыл соединение сразу за [DONE]: лента хранит полный ответ без пометки."""
        msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "ABORT уходит после DONE"}]
        session, r = stream_post(self.base, msgs)
        for raw in r:
            if raw.decode("utf-8", "replace").strip().endswith("[DONE]"):
                break
        r.close()
        row = history_row(self.base, session)
        self.assertIn("слог 5", row["content"], "клиент ушёл уже за кадром [DONE] — ответ был полным")
        self.assertFalse(row["stopped"], "уход клиента после штатного конца не остановка генерации")


if __name__ == "__main__":
    unittest.main()
