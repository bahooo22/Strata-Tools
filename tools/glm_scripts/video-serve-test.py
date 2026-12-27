"""VIDEO-MINIMAX: a real /v1/videos end-to-end run without the chat model (MockEngine) on port 8766.

    cd terminal && python -X utf8 <this file>
"""
import sys
import time
from pathlib import Path

HERE = Path(r"C:/Projects/Strata-3060Ti/engine/terminal")
sys.path.insert(0, str(HERE))
import fork_setup  # noqa: E402
from serve.frontend import ChatTemplate  # noqa: E402
from serve.server import ByteTokenizer, MockEngine, Service, serve  # noqa: E402
from serve import videos as videos_api  # noqa: E402

tok = ByteTokenizer()
eng = MockEngine(tok, "ok")
svc = Service(eng, tok, ChatTemplate(HERE / "serve" / "chat_template.jinja"))
cfg = dict(fork_setup.videos_section())
svc.videos = videos_api.VideoGen(cfg)
httpd = serve(svc, port=8766)
print(f"VIDEO-SERVE-UP port=8766 video={svc.videos.model}", flush=True)
while True:
    time.sleep(10)
