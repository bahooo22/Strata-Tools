# -*- coding: utf-8 -*-
"""Мерка достоверности переноса в носитель витрины docs/data.js.

Отвечает на вопрос «все ли данные правильно сохранены»: для каждой записи сверяем
числа (bytes/lines) с тем, что реально лежит в носителе или в файле-источнике,
заголовок — с первым h1 тела, путь — с существованием файла, содержимое — с дублями.

Режимы: --selftest, по умолчанию полный прогон с выводом JSON и текстовой сводки.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import sys

DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs")
DATA = DOCS / "data.js"
DEC = json.JSONDecoder()
MARKER = re.compile(r"window\.(STRATA_[A-Z_]+)\s*=\s*")


def blocks(js: str) -> dict:
    out = {}
    for m in MARKER.finditer(js):
        start = js.find("[", m.end())
        brace = js.find("{", m.end())
        if start == -1 and brace == -1:
            continue
        pos = min(x for x in (start, brace) if x != -1)
        obj, _ = DEC.raw_decode(js[pos:])
        out[m.group(1)] = obj
    return out


def first_h1(text: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return ""


def resolve_path(raw: str) -> pathlib.Path:
    p = pathlib.PurePath(str(raw).replace("\\", "/"))
    cand = (DOCS / p).resolve() if not p.is_absolute() else pathlib.Path(p)
    return cand


def measure(docs: list[dict]) -> dict:
    inline = [d for d in docs if d.get("content")]
    outside = [d for d in docs if not d.get("content")]
    bad_bytes: list[dict] = []
    bad_lines: list[dict] = []
    flag_mismatch: list[dict] = []
    title_ne_h1: list[dict] = []
    missing_on_disk: list[dict] = []
    outside_bytes = 0
    for d in docs:
        body = d.get("content") or ""
        path = resolve_path(d.get("path", ""))
        exists = path.exists()
        if body:
            want = len(body.encode("utf-8"))
            now_bytes = want
            now_lines = len(body.splitlines())
        elif exists:
            raw = path.read_bytes()
            now_bytes = len(raw)
            now_lines = raw.count(b"\n") + (0 if raw.endswith(b"\n") or not raw else 1)
        else:
            now_bytes = now_lines = -1
        if int(d.get("bytes", -1)) != now_bytes:
            bad_bytes.append({"path": d.get("path"), "записано": d.get("bytes"),
                              "факт": now_bytes, "дельта": (now_bytes - int(d.get("bytes", 0))) if now_bytes >= 0 else None})
        if int(d.get("lines", -1)) != now_lines:
            bad_lines.append({"path": d.get("path"), "записано": d.get("lines"), "факт": now_lines})
        if bool(d.get("content")) != bool(d.get("inline")):
            flag_mismatch.append({"path": d.get("path"), "inline": d.get("inline"),
                                  "тело": bool(body)})
        if not exists:
            missing_on_disk.append({"path": d.get("path"), "разрешённый": str(path)})
        elif not body:
            outside_bytes += now_bytes
        if body:
            h1 = first_h1(body)
            if h1 and h1 != str(d.get("title", "")).strip():
                title_ne_h1.append({"path": d.get("path"), "title": d.get("title"), "h1": h1})
    hashes: dict[str, list[str]] = {}
    for d in docs:
        body = d.get("content") or ""
        if not body:
            continue
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
        hashes.setdefault(digest, []).append(str(d.get("path")))
    dup_groups = {k: v for k, v in hashes.items() if len(v) > 1}
    dup_paths = sum(len(v) for v in dup_groups.values())
    dup_wasted = 0
    for k, v in dup_groups.items():
        first = next((d for d in docs if (d.get("content") or "") and
                      hashlib.sha256(d["content"].encode("utf-8")).hexdigest() == k), None)
        dup_wasted += len((first or {}).get("content", "").encode("utf-8")) * (len(v) - 1)
    return {
        "записей": len(docs),
        "сТелом": len(inline),
        "безТела": len(outside),
        "байтVTеле": sum(len((d.get("content") or "").encode("utf-8")) for d in docs),
        "байтЗаписано": sum(int(d.get("bytes", 0)) for d in docs),
        "байтВнеНосителяПроверяемых": outside_bytes,
        "расхожденийBytes": len(bad_bytes),
        "примерыBytes": bad_bytes[:12],
        "расхожденийLines": len(bad_lines),
        "примерыLines": bad_lines[:12],
        "флагInlineЛожный": len(flag_mismatch),
        "примерыФлага": flag_mismatch[:8],
        "путейНетНаДиске": len(missing_on_disk),
        "примерыПути": missing_on_disk[:12],
        "titleНеРавенH1": len(title_ne_h1),
        "примерыTitle": title_ne_h1[:12],
        "группДублей": len(dup_groups),
        "путейВДублях": dup_paths,
        "байтДублейСверхПервого": dup_wasted,
        "примерыДублей": sorted(dup_groups.values(), key=len, reverse=True)[:5],
    }


def selftest() -> int:
    # data.js заведомо существует в каноне и больше 5 байт: годится как «файл на диске» без записи в дерево.
    docs = [
        {"path": "a.md", "title": "A", "bytes": 8, "lines": 2, "inline": True, "content": "# Не A\nx\ny\n"},
        {"path": "data.js", "title": "B", "bytes": 5, "lines": 1, "inline": False},
        {"path": "nope/missing.md", "title": "M", "bytes": 3, "lines": 1, "inline": True, "content": "# M\ntext"},
        {"path": "c.md", "title": "C", "bytes": 9, "lines": 2, "inline": True, "content": "x\ny\n"},
        {"path": "d.md", "title": "E", "bytes": 9, "lines": 2, "inline": False, "content": "x\ny\n"},
    ]
    out = measure(docs)
    assert out["записей"] == 5, out
    assert out["сТелом"] == 4 and out["безТела"] == 1, out
    assert out["расхожденийBytes"] >= 3, out["расхожденийBytes"]
    assert out["путейНетНаДиске"] >= 1, out
    assert out["titleНеРавенH1"] >= 1, out
    assert out["флагInlineЛожный"] >= 1, out
    assert out["путейВДублях"] >= 2, out
    assert (DOCS / "data.js").exists() and (DOCS / "nope/missing.md").exists() is False
    print("DOCS_STORE_FIDELITY_SELFTEST_PASS: мерка ловит ложные bytes/lines, флаг inline, "
          "отсутствующий путь, несовпадение title и дубликаты содержимого")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=pathlib.Path, default=DATA)
    ap.add_argument("--out-dir", type=pathlib.Path)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    js = args.data.read_text(encoding="utf-8", errors="replace")
    found = blocks(js)
    if "STRATA_DOCS" not in found:
        print("СТРАТА_DOCS не найден в носителе", file=sys.stderr)
        return 2
    out = measure(found["STRATA_DOCS"])
    out["маркерыНосителя"] = sorted(found)
    out["носитель"] = str(args.data)
    out["размерНосителя"] = args.data.stat().st_size
    print(json.dumps(out, ensure_ascii=False, indent=1))
    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        (args.out_dir / "store-fidelity.json").write_text(
            json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
