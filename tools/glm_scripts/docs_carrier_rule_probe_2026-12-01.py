#!/usr/bin/env python3
"""Проверяет правила носителя docs: разрешение путей, байты, заголовок против h1, дубли, id объектов.

Снимает вопрос о природе расхождений, которые дала docs_store_fidelity_probe: та мера
резолвила пути иначе, чем лежат в data.js (записи вида ../engine/docs/...), и часть
«расхождений» оказалась дефектом резолва, а не данных.

Запуск:
  python -X utf8 docs_carrier_rule_probe_2026-12-01.py
  python -X utf8 docs_carrier_rule_probe_2026-12-01.py --selftest
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import pathlib
import re
import sys

DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs")
NAIVE_BASE = ["C:", "Projects", "Strata-3060Ti", "docs"]
H1 = re.compile(r"^#\s+(.+?)\s*$", re.M)
OBJ_ID = re.compile(r"qoder-all-log-[0-9a-z]+")


def blocks(js: str) -> dict[str, object]:
    dec = json.JSONDecoder()
    out: dict[str, object] = {}
    for m in re.finditer(r"window\.(STRATA_[A-Z_]+)\s*=\s*", js):
        head = js[m.end():m.end() + 2]
        if not any(ch in "[{" for ch in head):
            continue
        try:
            obj, _ = dec.raw_decode(js[m.end():])
        except ValueError:
            continue
        out[m.group(1)] = obj
    return out


def truthy_path(p: str, base: pathlib.Path) -> pathlib.Path:
    """Фактический путь записи: абсолютный как есть, относительный — от канона docs."""
    cleaned = (p or "").replace("\\", "/")
    if len(cleaned) > 1 and cleaned[1] == ":":
        return pathlib.Path(cleaned.replace("/", os.sep))
    return base / pathlib.PurePosixPath(cleaned.replace("/", "/")).as_posix().replace("/", os.sep)


def naive_path(p: str) -> pathlib.Path:
    """Резолв прежней меры: сегменты приклеиваются к канону без свёртки ../."""
    return pathlib.Path(os.sep.join(NAIVE_BASE + (p or "").replace("\\", "/").split("/")))


def measure(js: str, base: pathlib.Path) -> dict:
    docs = blocks(js).get("STRATA_DOCS") or []
    rules = collections.Counter()
    naive_diff = 0
    title = collections.Counter()
    title_examples = []
    dup_paths: collections.Counter = collections.Counter()
    obj_articles = {}
    for d in docs:
        p = d.get("path") or ""
        rec = int(d.get("bytes") or 0)
        real = truthy_path(p, base)
        if not real.exists():
            rules["файла нет на диске (верный резолв)"] += 1
        elif real.stat().st_size == rec:
            rules["bytes == размер файла (верный резолв)"] += 1
        elif len(real.read_bytes().replace(b"\r\n", b"\n")) == rec:
            rules["bytes == размер после нормализации CRLF"] += 1
        else:
            rules["bytes расходится (верный резолв)"] += 1
        npath = naive_path(p)
        if not (npath.exists() and npath.stat().st_size == rec):
            naive_diff += 1
        dup_paths[str(real).lower()] += 1
        text = ""
        if real.exists():
            try:
                text = real.read_text(encoding="utf-8", errors="replace")
            except OSError:
                text = ""
        m = H1.search(text)
        t = (d.get("title") or "").strip()
        if not m:
            title["файл без h1"] += 1
        elif m.group(1).strip() == t:
            title["совпадает"] += 1
        else:
            title["расходится"] += 1
            if len(title_examples) < 8:
                title_examples.append({"path": p, "носитель": t[:70], "файл": m.group(1).strip()[:70]})
        ids = set(OBJ_ID.findall(json.dumps(d, ensure_ascii=False)))
        if ids:
            obj_articles[p] = sorted(ids)
    flat = [i for v in obj_articles.values() for i in v]
    groups = collections.Counter()
    seen = {}
    for p in dup_paths:
        groups[pathlib.Path(p).name] += 1
    for d in docs:
        key = str(truthy_path(d.get("path") or "", base)).lower()
        seen.setdefault(key, []).append(d.get("path"))
    dup_groups = {k: v for k, v in seen.items() if len(v) > 1}
    extra_bytes = 0
    for v in dup_groups.values():
        sizes = [truthy_path(x, base).stat().st_size for x in v if truthy_path(x, base).exists()]
        extra_bytes += sum(sizes) - (max(sizes) if sizes else 0)
    return {
        "записей": len(docs),
        "правилаБайт": dict(rules),
        "расхожденийПриНаивномРезолве": naive_diff,
        "заголовки": dict(title),
        "примерыЗаголовков": title_examples,
        "группДублей": len(dup_groups),
        "путейВДублях": sum(len(v) for v in dup_groups.values()),
        "байтДублейСверхПервого": extra_bytes,
        "статейСИдОбъектов": obj_articles,
        "числоИдВНосителе": len(flat),
        "уникальныхИдВНосителе": len(set(flat)),
    }


def selftest() -> int:
    crlf = DOCS.parent / "engine" / "docs" / "research" / "README.md"
    if not crlf.exists():
        print("CARRIER_RULE_SELFTEST_SKIP: нет контрольного CRLF-файла", crlf)
        return 0
    raw, norm = crlf.stat().st_size, len(crlf.read_bytes().replace(b"\r\n", b"\n"))
    assert raw != norm, (raw, norm)
    recs = [
        {"path": "data.js", "title": "Заголовок не из файла", "bytes": (DOCS / "data.js").stat().st_size,
         "summary": "нет таких id"},
        {"path": "../engine/docs/research/README.md", "title": "x", "bytes": norm,
         "summary": "qoder-all-log-001 и qoder-all-log-002"},
        {"path": "meta/absent-file.md", "title": "y", "bytes": 5, "summary": "qoder-all-log-003"},
    ]
    out = measure("window.STRATA_DOCS = " + json.dumps(recs, ensure_ascii=False) + ";", DOCS)
    rules = out["правилаБайт"]
    assert rules.get("bytes == размер файла (верный резолв)") == 1, out
    assert rules.get("bytes == размер после нормализации CRLF") == 1, out
    assert rules.get("файла нет на диске (верный резолв)") == 1, out
    assert out["заголовки"].get("расходится") == 1, out
    assert out["уникальныхИдВНосителе"] == 3, out
    assert len(out["статейСИдОбъектов"].get("../engine/docs/research/README.md") or []) == 2, out
    print("CARRIER_RULE_SELFTEST_PASS: мера различает сырой размер и размер после нормализации CRLF, "
          "ловит отсутствующий файл, подменённый заголовок и id объектов формата qoder-all-log-001")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", type=pathlib.Path, default=DOCS)
    ap.add_argument("--out-dir", type=pathlib.Path)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    js = (args.docs / "data.js").read_text(encoding="utf-8", errors="replace")
    out = measure(js, args.docs)
    out["статейСИдОбъектов"] = {k: len(v) for k, v in out["статейСИдОбъектов"].items()}
    text = json.dumps(out, ensure_ascii=False, indent=2)
    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        (args.out_dir / "carrier-rule-probe.json").write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
