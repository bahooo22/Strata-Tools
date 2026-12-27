"""Smoke: pick the LTX video model from settings and render one clip through /v1/videos.

    python smoke_model_choice.py     # needs the serve at 127.0.0.1:8090
"""
import json
import time
import urllib.request

BASE = "http://127.0.0.1:8090"
OUT = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-12_session/video/ui-ltx-choice.webm"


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
    wait_health()
    s = call("/v1/settings")
    print("profiles:", [p["id"] for p in s["videos"]["profiles"]], "current:", s["videos"]["profile"])
    print("switch ->", call("/v1/settings", {"videos": {"profile": "ltx_q8_te4"}}))
    s = call("/v1/settings")
    print("now:", s["videos"]["profile"])
    t0 = time.time()
    r = call("/v1/videos", {"prompt": "A red fox runs through a snowy forest at dawn", "size": "512x288",
                            "frames": 25, "fps": 24, "seed": 7}, timeout=1200)
    print("clip:", round(time.time() - t0, 1), "s", r["data"][0]["url"].rsplit("/", 1)[-1], r["strata"].get("engine"))
    url = r["data"][0]["url"]
    with urllib.request.urlopen(url, timeout=120) as resp:
        open(OUT, "wb").write(resp.read())
    print("saved", OUT)
    print("back to minimax ->", call("/v1/settings", {"videos": {"profile": "video_minimax"}}))


if __name__ == "__main__":
    main()
