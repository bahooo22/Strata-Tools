import http.server, os, sys
class H(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        if path.split("?")[0] == "/probe.html":
            return r"E:/tmp/s36_probe.html"
        return super().translate_path(path)
    def log_message(self, *a):
        pass
os.chdir(r"C:/Projects/Strata-3060Ti/docs")
http.server.ThreadingHTTPServer(("127.0.0.1", 8792), H).serve_forever()
