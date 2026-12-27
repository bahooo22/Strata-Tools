"""Smoke: the UI-driven settings path — GET/POST /v1/settings, daemon start/stop, one clip through the daemon.

    python smoke_ui_settings.py     # needs the serve at 127.0.0.1:8090
"""
import base64
import json
import time
import urllib.request

BASE = "http://127.0.0.1:8090"
OUT = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-12_session/video/ui-settings-clip.webm"


def call(path, data=None, timeout=60):
    req = urllib.request.Request(BASE + path, data=(json.dumps(data).encode() if data is not None else None),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def wait_health(deadline=300):
    t0 = time.time()
    while time.time() - t0 < deadline:
        try:
            return call("/health", timeout=5)
        except Exception:
            time.sleep(3)
    raise SystemExit("serve did not come up")


def main():
    h = wait_health()
    print("health: video =", h.get("video_generation"), "tts =", h.get("tts"))
    s = call("/v1/settings")
    print("settings videos:", s["videos"])
    print("settings daemon:", s["daemon"])

    print("daemon start ->", call("/v1/videos/daemon", {"action": "start"}, timeout=120))
    print("settings put  ->", call("/v1/settings", {"videos": {"runner": "server",
                                                                "server_url": "http://127.0.0.1:8767"}}))
    s = call("/v1/settings")
    print("settings now: runner =", s["videos"]["runner"], "url =", s["videos"]["server_url"])

    t0 = time.time()
    r = call("/v1/videos", {"prompt": "A red fox runs through a snowy forest at dawn", "frames": 25,
                            "fps": 24, "seed": 7}, timeout=900)
    secs = time.time() - t0
    url = r["data"][0]["url"]
    print("video via daemon:", round(secs, 1), "s", url.rsplit("/", 1)[-1])
    with urllib.request.urlopen(url, timeout=120) as resp:
        open(OUT, "wb").write(resp.read())
    print("saved", OUT, r["strata"].get("runner"))

    print("daemon stop  ->", call("/v1/videos/daemon", {"action": "stop"}, timeout=60))


if __name__ == "__main__":
    main()
