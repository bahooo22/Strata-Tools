"""Независимая privacy-мерка по выходу H (log2md-package).

Проверяет три выхода из tmp/log2md-live:
1) иглы приватности (имя пользователя, пути томов, JWT, hex>=40, remnants дампов);
2) идемпотентность относительно канонного split_chat_export.public_body
   (сколько строк выхода меняется при повторном прогоне через канон - должно быть 0);
3) глубокая игла: тела сообщений, вытащенные из permission-check-дампа исходного
   .log, ищутся в готовом .md (должно быть 0 попаданий).
"""

import io
import json
import os
import re
import sys

DOCS = r"C:/Projects/Strata-3060Ti/docs"
sys.path.insert(0, DOCS)
import split_chat_export as sce  # noqa: E402

LIVE = r"C:/Projects/Strata-3060Ti/tmp/log2md-live"
RUNS = r"C:/Users/eXample/.qoder/logs/runs"

RE_USER = re.compile(r"eXample", re.I)
RE_DRIVE = re.compile(r"[A-Za-z]:[\\/]{1,2}(?:Users|Program Files|ProgramData|etmp)")
RE_JWT = re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,}")
RE_HEX = re.compile(r"\b[0-9a-fA-F]{40,}\b")
RE_B64 = re.compile(r"\b[A-Za-z0-9+/]{120,}={0,2}\b")
RE_DUMP = re.compile(r"\[permission-check\][^\n]{0,200}?context=\{")
RE_MSGS = re.compile(r'"(?:content|text|content[^"]*)"\s*:\s*"((?:[^"\\]|\\.){40,})"')
RE_MARK = re.compile(r"^### \*\*(You|Assistant)\*\*\s*$")


def scan(path):
    text = io.open(path, encoding="utf-8", newline="").read()
    lines = text.split("\n")
    hits = {
        "user": len(RE_USER.findall(text)),
        "drive": len(RE_DRIVE.findall(text)),
        "jwt": len(RE_JWT.findall(text)),
        "hex40": len(RE_HEX.findall(text)),
        "b64": len(RE_B64.findall(text)),
        "dump": len(RE_DUMP.findall(text)),
    }
    marks = sum(1 for l in lines if RE_MARK.match(l))
    changed = 0
    samples = []
    for l in lines:
        try:
            back = sce.public_body(l)
        except Exception as exc:  # noqa: BLE001
            return {"файл": os.path.basename(path), "ошибка": repr(exc)}
        if back != l:
            changed += 1
            if len(samples) < 3:
                samples.append(l[:110])
    return {"файл": os.path.basename(path), "байт": os.path.getsize(path),
            "строк": len(lines), "маркеров": marks, "иглы": hits,
            "канон_правит_строк": changed, "примеры": samples}


def deep_needles(log_name, md_name, limit=12):
    src = os.path.join(RUNS, log_name, "qodercli.log")
    dst = os.path.join(LIVE, md_name)
    if not os.path.exists(src) or not os.path.exists(dst):
        return {"пара": log_name[:34], "нет входа или выхода": True}
    out = io.open(dst, encoding="utf-8", errors="replace").read()
    needles = []
    with io.open(src, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if not RE_DUMP.search(line):
                continue
            for m in RE_MSGS.finditer(line):
                try:
                    frag = json.loads('"%s"' % m.group(1))
                except Exception:
                    continue
                frag = frag.strip()
                if len(frag) >= 40:
                    needles.append(frag[:160])
                    break
            if len(needles) >= limit:
                break
    leaked = [n for n in needles if n in out]
    return {"пара": log_name[:34], "дампов_игл": len(needles), "попаданий": len(leaked),
            "первые": [n[:70] for n in leaked[:2]]}


def main():
    md_files = sorted(f for f in os.listdir(LIVE) if f.endswith(".md"))
    print("выходов H: %d" % len(md_files))
    for f in md_files:
        r = scan(os.path.join(LIVE, f))
        print(json.dumps(r, ensure_ascii=False), flush=True)
    print("=== глубокая игла по дампам ===")
    for f in md_files:
        name = f[:-3]
        print(json.dumps(deep_needles(name, f), ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
