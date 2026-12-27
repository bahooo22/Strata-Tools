"""Smoke: one sd-server daemon restarts with the chosen profile and reuses the model on repeat clips.

    python smoke_daemon_profile.py     # needs the serve at 127.0.0.1:8090
"""
import json
import time
import urllib.request

BASE = "http://127.0.0.1:8090"
OUT1 = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-12_session/video/daemon-ltx-1.webm"
OUT2 = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-12_session/video/daemon-ltx-2.webm"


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


def clip(tag: str, out: str) -> float:
    t0 = time.time()
    r = call("/v1/videos", {"prompt": "A red fox runs through a snowy forest at dawn", "size": "512x288",
                            "frames": 25, "fps": 24, "seed": 7}, timeout=1800)
    secs = time.time() - t0
    url = r["data"][0]["url"]
    with urllib.request.urlopen(url, timeout=120) as resp:
        open(out, "wb").write(resp.read())
    print(f"{tag}: {secs:.1f} s", r["strata"].get("runner"), r["strata"].get("profile"))
    return secs


def main():
    wait_health()
    print("settings ->", call("/v1/settings", {"videos": {"profile": "ltx_q8_te4"}}))
    print("daemon start (ltx) ->", call("/v1/videos/daemon", {"action": "start", "profile": "ltx_q8_te4"},
                                        timeout=180))
    call("/v1/settings", {"videos": {"runner": "server"}})
    s = call("/v1/settings")
    print("runner:", s["videos"]["runner"], "daemon:", s["daemon"])
    clip("#1 (loads the model)", OUT1)
    clip("#2 (warm)", OUT2)
    print("daemon stop ->", call("/v1/videos/daemon", {"action": "stop"}))
    call("/v1/settings", {"videos": {"runner": "cli", "profile": "video_minimax"}})


if __name__ == "__main__":
    main()
