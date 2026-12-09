#!/usr/bin/env python3
"""Скачать kit-release-26 в G:/Strata и проверить размер/SHA-256 без печати токена."""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import urllib.error
import urllib.request
import zipfile

ARTIFACT_ID = 14866437204
EXPECTED_BYTES = 613379894
EXPECTED_SHA256 = "615ecf87ba82f9a2864cf65b0b7f62541705da022a6773aa6fa2a2d990ea0434"
URL = f"https://api.github.com/repos/bahooo22/Strata/actions/artifacts/{ARTIFACT_ID}/zip"


def token() -> str:
    result = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                            text=True, encoding="utf-8", errors="replace", capture_output=True, check=True)
    for line in result.stdout.splitlines():
        if line.startswith("password="):
            return line[len("password="):]
    raise RuntimeError("git credential fill не вернул password")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def download_url() -> str:
    request = urllib.request.Request(URL, headers={"Authorization": "Bearer " + token(),
                                                   "Accept": "application/vnd.github+json",
                                                   "User-Agent": "Strata-portable-acceptance"})
    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(request, timeout=120) as response:
            return response.geturl()
    except urllib.error.HTTPError as exc:
        if exc.code not in (301, 302, 303, 307, 308):
            raise
        location = exc.headers.get("Location", "")
        if not location:
            raise RuntimeError("artifact API вернул redirect без Location") from exc
        return location


def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while True:
            block = stream.read(4 << 20)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def safe_names(bundle: zipfile.ZipFile) -> list[str]:
    names = bundle.namelist()
    for name in names:
        path = pathlib.PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts or "\\" in name:
            raise RuntimeError(f"небезопасный путь в архиве: {name}")
    return names


def unpack(archive: pathlib.Path, target: pathlib.Path) -> dict:
    archive = archive.resolve()
    target = target.resolve()
    existing = [path for path in target.iterdir() if path.resolve() != archive] if target.exists() else []
    if any(path.suffix.lower() != ".zip" for path in existing):
        raise RuntimeError(f"каталог распаковки содержит не-архивные файлы: {target}")
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as outer:
        safe_names(outer)
        inner_names = [name for name in outer.namelist() if name.lower().endswith(".zip")]
        if len(inner_names) != 1:
            raise RuntimeError(f"wrapper должен содержать ровно один ZIP, найдено {len(inner_names)}")
        inner_data = outer.read(inner_names[0])
    inner = target / pathlib.PurePosixPath(inner_names[0]).name
    if inner.exists():
        if inner.stat().st_size != len(inner_data) or sha256_file(inner) != hashlib.sha256(inner_data).hexdigest():
            raise RuntimeError(f"внутренний ZIP не совпадает с wrapper: {inner}")
    else:
        inner.write_bytes(inner_data)
    with zipfile.ZipFile(inner) as bundle:
        names = safe_names(bundle)
        required = {"START.bat", "bin/strata-q36.exe", "kit/serve/server.py"}
        missing = sorted(required - set(names))
        if missing:
            raise RuntimeError("во внутреннем ZIP нет обязательных файлов: " + ", ".join(missing))
        bundle.extractall(target)
    exe = target / "bin" / "strata-q36.exe"
    return {"target": str(target), "wrapperEntries": len(zipfile.ZipFile(archive).namelist()),
            "inner": str(inner), "innerBytes": inner.stat().st_size,
            "innerSha256": sha256_file(inner), "files": len(names), "exeBytes": exe.stat().st_size,
            "exeSha256": sha256_file(exe)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=pathlib.Path, default=pathlib.Path(r"G:/Strata/kit-release-26.zip"))
    parser.add_argument("--unpack", action="store_true")
    parser.add_argument("--unpack-only", action="store_true")
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    part = args.out.with_suffix(args.out.suffix + ".part")
    if args.unpack_only:
        if not args.out.is_file():
            raise RuntimeError(f"нет готового архива: {args.out}")
        size = args.out.stat().st_size
        digest = sha256_file(args.out)
    else:
        request = urllib.request.Request(download_url(), headers={"User-Agent": "Strata-portable-acceptance"})
        h = hashlib.sha256()
        size = 0
        with urllib.request.urlopen(request, timeout=120) as response, part.open("wb") as stream:
            while True:
                block = response.read(4 << 20)
                if not block:
                    break
                stream.write(block)
                h.update(block)
                size += len(block)
        digest = h.hexdigest()
    result = {"path": str(args.out), "bytes": size, "sha256": digest,
              "bytes_ok": size == EXPECTED_BYTES, "sha256_ok": digest == EXPECTED_SHA256}
    if size != EXPECTED_BYTES or digest != EXPECTED_SHA256:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        raise RuntimeError("artifact size/SHA mismatch; .part оставлен для разбора")
    if not args.unpack_only:
        part.replace(args.out)
    if args.unpack or args.unpack_only:
        result["unpack"] = unpack(args.out, args.out.parent)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
