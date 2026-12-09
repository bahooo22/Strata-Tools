"""llama-нога берёт CI-скрипты из Strata main по API ref=main: сверяем remote и локал.

    python -X utf8 E:/tmp/kit369_remote_deps.py

Мера отвечает на вопрос «покраснеет ли нога после включения Actions по причине отсутствия
или устаревания файла». Печатает для каждого файла: HTTP remote, sha256 remote против sha256
локального файла и есть ли локальные незапушенные отличия.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import urllib.error
import urllib.request

ENGINE = r"C:\Projects\Strata-3060Ti\engine"
NEEDED = [
    "packaging/kit/ci/build_kit.ps1",
    "packaging/kit/ci/install_cuda_redist.ps1",
    "packaging/kit/ci/patch_markers.py",
    "packaging/kit/ci/patch-markers.json",
    "packaging/kit/ci/verify_zip.sh",
    "packaging/kit/ci/kit_dll_deps.py",
    "packaging/kit/START.bat",
]


def raw(url: str):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "strata-harness/1.0"})
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    except Exception as e:
        return -1, ("%s: %s" % (type(e).__name__, e)).encode()


def main() -> int:
    print("== файлы, которые llama-нога берёт из bahooo22/Strata@main")
    for p in NEEDED:
        rc, body = raw("https://raw.githubusercontent.com/bahooo22/Strata/main/" + p)
        local = os.path.join(ENGINE, *p.split("/"))
        loc_sha = "-"
        if os.path.exists(local):
            with open(local, "rb") as f:
                loc_sha = hashlib.sha256(f.read()).hexdigest()[:12]
        rem_sha = hashlib.sha256(body).hexdigest()[:12] if rc == 200 else "HTTP %s" % rc
        same = "одинаковы" if (rc == 200 and rem_sha == loc_sha) else "РАЗЛИЧАЮТСЯ"
        print("  %-42s remote %s  local %s -> %s" % (p, rem_sha, loc_sha, same))
    print("== что трогают два незапушенных коммита")
    for c in ("8201cd8f", "4ae16485"):
        out = subprocess.run(["git", "-C", ENGINE, "show", "--name-only", "--format=%h %s", c],
                             capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
        print("  " + out.strip().replace("\n", "\n  "))
    print("== реестр маркеров: сколько записей на движок в remote-версии")
    rc, body = raw("https://raw.githubusercontent.com/bahooo22/Strata/main/packaging/kit/ci/patch-markers.json")
    if rc == 200:
        data = json.loads(body.decode("utf-8", "replace"))
        for k, v in (data.items() if isinstance(data, dict) else []):
            if isinstance(v, list):
                print("  %-16s markers=%d" % (k, len(v)))
            elif isinstance(v, dict):
                print("  %-16s keys=%s" % (k, sorted(v)[:8]))
    else:
        print("  patch-markers.json HTTP %s" % rc)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
