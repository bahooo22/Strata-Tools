import http.server, os

PROBE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs_mmd_probe_2026-12-01.html")
DOCS = r"C:/Projects/Strata-3060Ti/docs"
PORT = 8793


class H(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        if path.split("?")[0] in ("/probe.html", "/probe2.html"):
            return PROBE
        return super().translate_path(path)

    def log_message(self, *a):
        pass


os.chdir(DOCS)
print("stand on", PORT, "probe", PROBE, flush=True)
http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
